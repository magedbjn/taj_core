import frappe

from frappe.model.document import Document
from frappe.utils import flt

from taj_core.catering.services.calculation_engine import (
    calculate_dish_doc,
    calculate_menu_plan,
)


class CateringProductionPlan(Document):
    def validate(self):
        if not self.center:
            frappe.throw("Center is required.")

    @frappe.whitelist()
    def generate_plan(self):
        from taj_core.catering.services.demand_engine import (
            get_center_demand,
        )

        demand = get_center_demand(
            self.center,
            self.service_period,
            self.meal_type,
        )

        person_qty = flt(
            demand.get("effective_persons")
        )

        if person_qty <= 0:
            frappe.throw(
                "Effective persons must be greater than zero."
            )

        self.person_qty = person_qty

        demand_rows = list(
            demand.get("rows") or []
        )

        if not demand_rows:
            demand_rows = [
                frappe._dict(
                    location=None,
                    buffet=None,
                    person_qty=person_qty,
                )
            ]

        scopes = self._build_dish_adjustment_scopes(
            demand_rows
        )

        rows = []

        for demand_row in demand_rows:
            row_persons = flt(
                demand_row.get("person_qty")
            )

            if row_persons <= 0:
                continue

            location = demand_row.get("location")
            buffet = demand_row.get("buffet")

            factors = self._dish_factors_for_demand_row(
                location=location,
                buffet=buffet,
                row_persons=row_persons,
                scopes=scopes,
            )

            result = calculate_menu_plan(
                menu_name=self.catering_menu,
                person_qty=row_persons,
                service_period=self.service_period,
                meal_type=self.meal_type,
                dish_demand_factors=factors,
            )

            calculated_rows = (
                result.get("rows") or []
            )

            for row in calculated_rows:
                row["location"] = location
                row["buffet"] = buffet

            rows.extend(calculated_rows)

        self.set("items", [])

        for idx, row in enumerate(
            rows,
            start=1,
        ):
            row["sequence"] = idx
            self.append("items", row)

        self.calculated_on = frappe.utils.now()
        self.calculation_status = "Calculated"

        return {
            "person_qty": person_qty,
            "rows": rows,
            "demand": demand,
        }

    @staticmethod
    def _primary_demand_row(calculation):
        """
        Return the operational demand row used as the quantity basis
        for a Dish Adjustment.

        Simple dishes have one direct demand row.

        Batch Cook recipes use the Main Driver row.  This keeps a
        quantity adjustment in the real demand UOM (Kg, Piece, Pouch,
        etc.) rather than incorrectly treating it as a person count.
        """
        rows = (
            calculation.get("rows")
            if isinstance(calculation, dict)
            else None
        ) or []

        if not rows:
            frappe.throw(
                "Dish Adjustment cannot determine the dish demand row."
            )

        main_driver = next(
            (
                row
                for row in rows
                if (
                    row.get("material_role")
                    == "Main Driver"
                )
            ),
            None,
        )

        return main_driver or rows[0]

    @classmethod
    def _dish_scope_base_demand(
        cls,
        dish,
        scope_persons,
    ):
        """
        Calculate the unadjusted Base Demand for the whole adjustment
        scope and return (quantity, UOM).

        Expected Increase is deliberately NOT used as the adjustment
        basis.  The quantity layers remain:

            Base Demand
            -> Dish Adjustment
            -> Expected Increase
            -> Production / Purchase / Issue / Runs / Output
        """
        scope_persons = max(
            flt(scope_persons),
            0.0,
        )

        if scope_persons <= 0:
            return 0.0, None

        dish_doc = frappe.get_doc(
            "Catering Dish",
            dish,
        )

        calculation = calculate_dish_doc(
            dish_doc,
            person_qty=scope_persons,
            demand_factor=1.0,
        )

        row = cls._primary_demand_row(
            calculation
        )

        return (
            max(
                flt(
                    row.get(
                        "base_demand_qty"
                    )
                ),
                0.0,
            ),
            row.get("demand_uom"),
        )

    @staticmethod
    def _adjustment_factor(
        scope_base_qty,
        adjustment_type,
        value,
    ):
        """
        Convert a Dish Adjustment into a multiplier.

        Percentage is naturally a multiplier.

        Add Qty and Override operate on the dish's Base Demand quantity,
        NOT on person count.  The resulting multiplier is then passed
        into the calculation engine so every downstream quantity is
        recalculated consistently.
        """
        scope_base_qty = max(
            flt(scope_base_qty),
            0.0,
        )

        value = flt(value)

        if adjustment_type == "Percentage":
            return max(
                0.0,
                1.0 + value / 100.0,
            )

        if adjustment_type == "Add Qty":
            if scope_base_qty <= 0:
                if value == 0:
                    return 0.0

                frappe.throw(
                    "Add Qty requires a positive Base Demand."
                )

            return max(
                0.0,
                (
                    scope_base_qty
                    + value
                )
                / scope_base_qty,
            )

        if adjustment_type == "Override":
            if value < 0:
                frappe.throw(
                    "Override quantity cannot be negative."
                )

            if scope_base_qty <= 0:
                if value == 0:
                    return 0.0

                frappe.throw(
                    "Override requires a positive Base Demand."
                )

            return (
                value
                / scope_base_qty
            )

        frappe.throw(
            "Unsupported Dish Adjustment Type: "
            f"{adjustment_type}"
        )

    def _build_dish_adjustment_scopes(
        self,
        demand_rows,
    ):
        """
        Build one adjustment rule for each Dish/scope.

        General rule:
            scope = all effective persons.

        Location rule:
            scope = effective persons in that Location.

        Percentage:
            applies directly as a percentage.

        Add Qty / Override:
            value is expressed in the Dish demand UOM.
            For Batch Cook this is the Main Driver demand UOM.

        A Location-specific rule takes precedence over the general rule
        for that Dish inside the matching Location.
        """
        general = {}
        by_location = {}

        total_persons = sum(
            max(
                flt(
                    row.get("person_qty")
                ),
                0.0,
            )
            for row in demand_rows
        )

        location_totals = {}

        for row in demand_rows:
            location = (
                row.get("location")
                or None
            )

            location_totals[location] = (
                location_totals.get(
                    location,
                    0.0,
                )
                + max(
                    flt(
                        row.get("person_qty")
                    ),
                    0.0,
                )
            )

        seen_general = set()
        seen_location = set()

        for rule in (
            self.dish_adjustments or []
        ):
            dish = rule.dish

            if not dish:
                continue

            location = (
                rule.location
                or None
            )

            if location:
                key = (
                    dish,
                    location,
                )

                if key in seen_location:
                    frappe.throw(
                        "Duplicate Dish Adjustment "
                        f"for {dish} / {location}."
                    )

                seen_location.add(key)

            else:
                if dish in seen_general:
                    frappe.throw(
                        "Duplicate general Dish Adjustment "
                        f"for {dish}."
                    )

                seen_general.add(dish)

            scope_persons = (
                location_totals.get(
                    location,
                    0.0,
                )
                if location
                else total_persons
            )

            adjustment_type = (
                rule.adjustment_type
            )

            value = flt(
                rule.value
            )

            demand_uom = None
            scope_base_qty = None

            if adjustment_type in {
                "Add Qty",
                "Override",
            }:
                (
                    scope_base_qty,
                    demand_uom,
                ) = (
                    self._dish_scope_base_demand(
                        dish,
                        scope_persons,
                    )
                )

                rule_uom = (
                    getattr(
                        rule,
                        "uom",
                        None,
                    )
                    or None
                )

                if not rule_uom:
                    frappe.throw(
                        f"{adjustment_type} for {dish} "
                        "requires UOM."
                    )

                if (
                    demand_uom
                    and rule_uom != demand_uom
                ):
                    frappe.throw(
                        f"{adjustment_type} for {dish}: "
                        f"UOM must be {demand_uom}, "
                        f"not {rule_uom}."
                    )

                factor = (
                    self._adjustment_factor(
                        scope_base_qty,
                        adjustment_type,
                        value,
                    )
                )

            else:
                factor = (
                    self._adjustment_factor(
                        1.0,
                        adjustment_type,
                        value,
                    )
                )

            entry = {
                "dish": dish,
                "location": location,
                "factor": factor,
                "scope_persons": (
                    scope_persons
                ),
                "scope_base_qty": (
                    scope_base_qty
                ),
                "demand_uom": (
                    demand_uom
                ),
                "adjustment_type": (
                    adjustment_type
                ),
                "value": value,
                "uom": (
                    getattr(
                        rule,
                        "uom",
                        None,
                    )
                    or None
                ),
            }

            if location:
                by_location[
                    (
                        dish,
                        location,
                    )
                ] = entry
            else:
                general[dish] = entry

        return {
            "general": general,
            "by_location": by_location,
            "total_persons": (
                total_persons
            ),
            "location_totals": (
                location_totals
            ),
        }

    def _dish_factors_for_demand_row(
        self,
        location,
        buffet,
        row_persons,
        scopes,
    ):
        """
        Return one demand multiplier per Dish for this operational
        Location/Buffet row.

        Scope-level quantity adjustments are distributed proportionally
        over the Buffet rows because the same factor is applied to every
        row in the scope.

        Location-specific rules override the general rule.
        """
        del buffet
        del row_persons

        result = {}

        dishes = set(
            scopes["general"]
        )

        dishes.update(
            dish
            for dish, rule_location
            in scopes["by_location"]
            if rule_location == location
        )

        for dish in dishes:
            specific = (
                scopes[
                    "by_location"
                ].get(
                    (
                        dish,
                        location,
                    )
                )
            )

            rule = (
                specific
                or scopes[
                    "general"
                ].get(dish)
            )

            if rule:
                result[dish] = (
                    rule["factor"]
                )

        return result

    def _apply_dish_adjustments(
        self,
        rows,
    ):
        """
        Deprecated compatibility guard.

        Dish adjustments must be applied before calculation through
        dish_demand_factors. Mutating calculated rows would leave
        Purchase, Issue, Runs, Materials and Output inconsistent.
        """
        if self.dish_adjustments:
            frappe.throw(
                "Dish adjustments must be applied before "
                "the calculation engine."
            )

        return rows
