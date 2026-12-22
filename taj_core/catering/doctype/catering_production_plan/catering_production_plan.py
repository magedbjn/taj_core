import json
import math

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

        if not math.isfinite(flt(self.person_qty)) or flt(self.person_qty) < 0:
            frappe.throw("Person Qty must be finite and non-negative.")

        for row in self.items or []:
            for field in ("base_demand_qty", "effective_demand_qty", "production_qty", "purchase_qty", "issue_qty", "batch_size", "runs", "output_qty", "exact_qty", "receiving_qty", "cooking_time_minutes"):
                value = flt(row.get(field))
                if not math.isfinite(value) or value < 0:
                    frappe.throw(f"Row {row.idx}: {field} must be finite and non-negative.")
            for field in ("increase_qty", "rounding_difference_qty", "temperature_c"):
                if not math.isfinite(flt(row.get(field))):
                    frappe.throw(f"Row {row.idx}: {field} must be finite.")

        if self.get("demand_mode") == "Beneficiary":
            from taj_core.catering.services.production_snapshot import (
                validate_production_snapshot,
            )

            try:
                validate_production_snapshot(
                    self.person_qty,
                    self.get("distribution_details") or [],
                    self.get("items") or [],
                )
            except ValueError as exc:
                frappe.throw(str(exc))

    @frappe.whitelist()
    def generate_plan(self):
        from taj_core.catering.services.menu_validation import require_menu
        self.check_permission(
            "create" if self.is_new() else "write"
        )
        center = frappe.get_doc("Catering Center", self.center)
        center.check_permission("read")
        if center.disabled:
            frappe.throw("Cannot calculate production for a disabled center.")
        require_menu(self.catering_menu)

        if int(self.get("docstatus") or 0) != 0:
            frappe.throw(
                "Only draft Production Plans can be recalculated."
            )

        if not self.is_new():
            existing_mr = self._get_active_material_request()

            if existing_mr:
                frappe.throw(
                    "Material Request "
                    f"{existing_mr} already exists for this plan. "
                    "Cancel it before recalculating the Production Plan."
                )

        from taj_core.catering.services.demand_engine import (
            get_center_demand,
        )

        demand = get_center_demand(
            self.center,
            self.service_period,
            self.meal_type,
        )

        if demand.get("demand_mode") == "Beneficiary":
            self._require_beneficiary_schema()

            prepared = self._prepare_beneficiary_production(
                demand
            )

            return self._apply_beneficiary_production(
                prepared,
                demand,
            )

        if self.get("demand_mode") == "Beneficiary":
            frappe.throw(
                "A beneficiary plan cannot be recalculated "
                "using legacy demand mode."
            )

        person_qty = flt(
            demand.get("effective_persons")
        )

        if not math.isfinite(person_qty) or person_qty <= 0:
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
                service_location=location,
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
            child = self.append("items", row)
            if row.get("item_code"):
                from taj_core.catering.services.consolidated_purchase import _material_rule

                if row.get("purchase_required") == 0:
                    rule = {"required": 0, "purchase_uom": None,
                            "pack_qty": 0, "content_uom": None, "rounding": "Exact"}
                else:
                    rule = _material_rule(self, child)
                child.purchase_rule_snapshot = json.dumps(rule, sort_keys=True)

        self.calculated_on = frappe.utils.now()
        self.calculation_status = "Calculated"

        return {
            "person_qty": person_qty,
            "rows": rows,
            "demand": demand,
        }

    @staticmethod
    def _require_beneficiary_schema():
        from taj_core.catering.services.production_readiness import (
            missing_production_schema,
        )

        missing = missing_production_schema(
            frappe.db.exists,
            frappe.db.has_column,
            frappe.get_meta,
        )

        if missing:
            frappe.throw(
                "Beneficiary production schema is not ready: "
                + ", ".join(missing)
            )

    def _apply_beneficiary_production(
        self,
        prepared,
        demand,
    ):
        from taj_core.catering.services.production_snapshot import (
            validate_production_snapshot,
        )

        from taj_core.catering.services.consolidated_purchase import (
            _material_rule,
        )

        rows = prepared["rows"]
        distribution = prepared["distribution_details"]

        validate_production_snapshot(
            prepared["person_qty"],
            distribution,
            rows,
        )

        self.person_qty = prepared["person_qty"]
        self.demand_mode = "Beneficiary"

        self.center_name_snapshot = (
            prepared["center_name_snapshot"]
        )

        self.center_color_snapshot = (
            prepared["center_color_snapshot"]
        )

        self.set("distribution_details", [])

        for row in distribution:
            self.append("distribution_details", row)

        self.set("items", [])

        for idx, source in enumerate(rows, start=1):
            row = dict(source)
            row["sequence"] = idx

            child = self.append("items", row)

            if row.get("item_code"):
                if row.get("purchase_required") == 0:
                    rule = {
                        "required": 0,
                        "purchase_uom": None,
                        "pack_qty": 0,
                        "content_uom": None,
                        "rounding": "Exact",
                    }
                else:
                    rule = _material_rule(self, child)

                child.purchase_rule_snapshot = json.dumps(
                    rule,
                    sort_keys=True,
                )

        validate_production_snapshot(
            self.person_qty,
            self.distribution_details,
            self.items,
        )

        self.calculated_on = frappe.utils.now()
        self.calculation_status = "Calculated"

        return {
            "person_qty": self.person_qty,
            "rows": rows,
            "demand": demand,
            "distribution_details": distribution,
        }

    def _prepare_beneficiary_production(self, demand):
        from taj_core.catering.services.grouped_production import (
            calculate_grouped_production,
        )

        from taj_core.catering.services.production_snapshot import (
            prepare_distribution_snapshot,
            validate_production_snapshot,
        )

        result = calculate_grouped_production(
            demand=demand,
            menu_name=self.catering_menu,
            service_period=self.service_period,
            meal_type=self.meal_type,
            build_scopes=self._build_dish_adjustment_scopes,
            get_factors=self._dish_factors_for_demand_row,
            calculate_menu=calculate_menu_plan,
            dish_adjustments=self.get("dish_adjustments") or [],
        )

        distribution = prepare_distribution_snapshot(
            result["distribution_rows"],
            resolve_name=frappe.db.get_value,
        )

        validate_production_snapshot(
            result["effective_persons"],
            distribution,
            result["rows"],
        )

        center = frappe.get_doc(
            "Catering Center",
            self.center,
        )

        return {
            "person_qty": int(result["effective_persons"]),
            "demand_mode": "Beneficiary",
            "center_name_snapshot": (
                center.get("center_name") or center.name
            ),
            "center_color_snapshot": (
                center.get("center_color") or "#555555"
            ),
            "distribution_details": distribution,
            "rows": result["rows"],
        }

    def _material_request_title(self):
        if not self.name:
            return None

        return (
            "Catering Purchase | "
            f"{self.name}"
        )

    def _get_active_material_request(self):
        linked = self.get(
            "material_request"
        )

        if (
            linked
            and frappe.db.exists(
                "Material Request",
                {
                    "name": linked,
                    "docstatus": ["<", 2],
                },
            )
        ):
            return linked

        title = (
            self._material_request_title()
        )

        if not title:
            return None

        return frappe.db.get_value(
            "Material Request",
            {
                "title": title,
                "material_request_type": "Purchase",
                "docstatus": ["<", 2],
            },
            "name",
        )

    @staticmethod
    def _item_uom_factors(item_doc):
        stock_uom = item_doc.get(
            "stock_uom"
        )

        factors = {}

        if stock_uom:
            factors[stock_uom] = 1.0

        for row in (
            item_doc.get("uoms") or []
        ):
            uom = row.get("uom")
            factor = flt(
                row.get(
                    "conversion_factor"
                )
            )

            if uom and factor > 0:
                factors[uom] = factor

        return factors

    @classmethod
    def _resolve_material_request_uom(
        cls,
        item_doc,
        requested_uom,
        pack_content_qty=0,
        pack_content_uom=None,
    ):
        """
        Translate the Catering purchase package into a valid Item UOM.

        Catering can deliberately use a simple operational name such as
        "Bag" while ERPNext Item master uses "Bag (40k)".

        No Item/UOM master data is modified.  A fallback is accepted only
        when the Item UOM conversion exactly matches the Catering package
        content.
        """
        stock_uom = item_doc.get(
            "stock_uom"
        )

        if not stock_uom:
            frappe.throw(
                f"Item {item_doc.name} has no Stock UOM."
            )

        if not requested_uom:
            frappe.throw(
                f"Item {item_doc.name}: Purchase UOM is missing."
            )

        factors = cls._item_uom_factors(
            item_doc
        )

        import math

        exact_factor = factors.get(requested_uom)
        expected_factor = None

        if pack_content_qty or pack_content_uom:
            content_qty = flt(pack_content_qty)
            content_factor = factors.get(pack_content_uom)

            if (
                not math.isfinite(content_qty)
                or content_qty <= 0
                or not content_factor
                or not math.isfinite(content_factor)
                or content_factor <= 0
            ):
                frappe.throw(
                    f"Item {item_doc.name}: Invalid package conversion."
                )

            expected_factor = content_qty * content_factor

            if (
                not math.isfinite(expected_factor)
                or expected_factor <= 0
            ):
                frappe.throw(
                    f"Item {item_doc.name}: Invalid package factor."
                )

        if exact_factor is not None:
            if (
                not math.isfinite(exact_factor)
                or exact_factor <= 0
            ):
                frappe.throw(
                    f"Item {item_doc.name}: Invalid Item UOM factor."
                )

            if expected_factor is not None and not math.isclose(
                exact_factor, expected_factor,
                rel_tol=0, abs_tol=1e-7
            ):
                frappe.throw(
                    f"Item {item_doc.name}: Purchase UOM "
                    "does not match Catering package conversion."
                )

            return requested_uom, exact_factor

        if expected_factor is None:
            frappe.throw(
                f"Item {item_doc.name}: No valid package conversion."
            )

        candidates = [
            uom
            for uom, factor in factors.items()
            if math.isfinite(factor)
            and factor > 0
            and math.isclose(
                factor, expected_factor,
                rel_tol=0, abs_tol=1e-7
            )
        ]

        purchase_uom = item_doc.get(
            "purchase_uom"
        )

        if (
            purchase_uom
            and purchase_uom
            in candidates
        ):
            return (
                purchase_uom,
                factors[
                    purchase_uom
                ],
            )

        if len(candidates) == 1:
            matched_uom = (
                candidates[0]
            )

            return (
                matched_uom,
                factors[
                    matched_uom
                ],
            )

        if not candidates:
            frappe.throw(
                f"Item {item_doc.name}: no Item UOM conversion "
                f"matches Catering package "
                f"{content_qty:g} {pack_content_uom} "
                f"for {requested_uom}."
            )

        frappe.throw(
            f"Item {item_doc.name}: multiple Item UOMs match "
            f"{content_qty:g} {pack_content_uom}. "
            "Set the correct Default Purchase UOM on the Item."
        )

    def _purchase_pack_spec(self, row):
        """
        Return the package content entered in Catering Dish.

        This is used only to match a Catering operational package to an
        existing ERPNext Item UOM. It never changes Item master data.
        """
        snapshot = row.get("purchase_rule_snapshot") if hasattr(row, "get") else None
        if snapshot:
            rule = json.loads(snapshot)
            return flt(rule["pack_qty"]), rule["content_uom"]

        if not row.dish:
            return (
                0.0,
                None,
            )

        dish = frappe.get_doc(
            "Catering Dish",
            row.dish,
        )

        if row.row_kind == "Direct Item":
            return (
                flt(
                    dish.get(
                        "purchase_pack_qty"
                    )
                ),
                dish.get(
                    "purchase_pack_content_uom"
                ),
            )

        matches = []

        for material in (
            dish.get("materials")
            or []
        ):
            if (
                material.get(
                    "material_item"
                )
                != row.item_code
            ):
                continue

            include = material.get(
                "include_in_purchase"
            )

            if (
                include is not None
                and not int(
                    flt(include)
                )
            ):
                continue

            material_purchase_uom = (
                material.get(
                    "purchase_uom"
                )
                or material.get("uom")
            )

            if (
                row.purchase_uom
                and material_purchase_uom
                != row.purchase_uom
            ):
                continue

            matches.append(
                material
            )

        if len(matches) > 1:
            frappe.throw(
                f"Dish {row.dish}: multiple purchase rules "
                f"found for Item {row.item_code}."
            )

        if not matches:
            return (
                0.0,
                None,
            )

        material = matches[0]

        return (
            flt(
                material.get(
                    "purchase_pack_qty"
                )
            ),
            material.get(
                "purchase_pack_content_uom"
            ),
        )

    def _build_material_request_items(self):
        """
        Build the calculated Material Requirement.

        Purchase quantities are taken exactly from the Production Plan.
        Rows are aggregated only after the Catering purchase rounding has
        already been calculated.
        """
        grouped = {}

        for row in (
            self.items or []
        ):
            purchase_qty = flt(
                row.purchase_qty
            )

            if not math.isfinite(purchase_qty) or purchase_qty < 0:
                frappe.throw(f"Row {row.idx}: Invalid purchase quantity.")
            if purchase_qty == 0:
                continue

            if not row.item_code:
                frappe.throw(
                    f"Row #{row.idx}: purchase quantity exists "
                    "but ERPNext Item is missing."
                )

            item = frappe.get_doc(
                "Item",
                row.item_code,
            )

            item.check_permission("read")
            if item.disabled:
                frappe.throw(f"Item {row.item_code} is disabled.")
            if not int(
                flt(
                    item.get(
                        "is_purchase_item"
                    )
                )
            ):
                frappe.throw(
                    f"Item {row.item_code} is not enabled for Purchase."
                )

            (
                pack_content_qty,
                pack_content_uom,
            ) = (
                self._purchase_pack_spec(
                    row
                )
            )

            (
                mr_uom,
                conversion_factor,
            ) = (
                self._resolve_material_request_uom(
                    item,
                    row.purchase_uom,
                    pack_content_qty,
                    pack_content_uom,
                )
            )

            key = (
                row.item_code,
                mr_uom,
                round(
                    flt(
                        conversion_factor
                    ),
                    9,
                ),
            )

            if key not in grouped:
                grouped[key] = {
                    "item_code":
                        row.item_code,
                    "item_name":
                        item.get(
                            "item_name"
                        ),
                    "qty": 0.0,
                    "uom": mr_uom,
                    "conversion_factor":
                        flt(
                            conversion_factor
                        ),
                    "stock_uom":
                        item.get(
                            "stock_uom"
                        ),
                }

            grouped[key]["qty"] += (
                purchase_qty
            )

        return sorted(
            grouped.values(),
            key=lambda row: (
                row["item_code"],
                row["uom"],
            ),
        )

    @staticmethod
    def _default_company():
        company = (
            frappe.defaults
            .get_user_default(
                "Company"
            )
            or frappe.db
            .get_single_value(
                "Global Defaults",
                "default_company",
            )
        )

        if company:
            return company

        companies = frappe.get_all(
            "Company",
            pluck="name",
            limit_page_length=2,
        )

        if len(companies) == 1:
            return companies[0]

        frappe.throw(
            "Default Company is required before creating "
            "a Material Request."
        )

    def _lock_for_purchase(self):
        """Serialize purchase creation for the same saved plan."""
        self.check_permission("write")
        rows = frappe.db.sql(
            "SELECT name FROM `tabCatering Production Plan` WHERE name=%s FOR UPDATE",
            (self.name,),
        )
        if not rows:
            frappe.throw("Production Plan no longer exists.")
        self.reload()
        self.check_permission("write")

    @frappe.whitelist(methods=["POST"])
    def create_material_request(self):
        """
        Create one ERPNext Purchase Material Request from the calculated
        Catering purchase requirement.

        The Material Request remains Draft for purchasing review.
        Customer, Tax, Item, UOM and Warehouse masters are never modified.
        """
        from taj_core.catering.services.menu_validation import require_menu
        if self.is_new():
            frappe.throw(
                "Save the Production Plan before creating "
                "a Material Request."
            )

        self._lock_for_purchase()
        require_menu(self.catering_menu)
        if int(self.docstatus or 0) == 2:
            frappe.throw("Cannot create a Material Request for a cancelled plan.")
        self.validate()

        if self.calculation_status not in {
            "Calculated",
            "Reviewed",
        }:
            frappe.throw(
                "Generate the Production Plan before creating "
                "a Material Request."
            )

        existing = (
            self._get_active_material_request()
        )

        if existing:
            frappe.get_doc("Material Request", existing).check_permission("read")
            return {
                "material_request":
                    existing,
                "created": False,
            }

        requirement = (
            self._build_material_request_items()
        )

        if not requirement:
            frappe.throw(
                "There are no purchase requirements "
                "in this Production Plan."
            )

        company = (
            self._default_company()
        )

        schedule_date = (
            frappe.utils.today()
        )

        mr = frappe.new_doc(
            "Material Request"
        )

        mr.material_request_type = (
            "Purchase"
        )

        mr.company = company
        mr.transaction_date = (
            frappe.utils.today()
        )

        mr.schedule_date = (
            schedule_date
        )

        mr.title = (
            self._material_request_title()
        )

        for item in requirement:
            mr.append(
                "items",
                {
                    "item_code":
                        item[
                            "item_code"
                        ],
                    "qty":
                        item["qty"],
                    "uom":
                        item["uom"],
                    "conversion_factor":
                        item[
                            "conversion_factor"
                        ],
                    "stock_uom":
                        item[
                            "stock_uom"
                        ],
                    "schedule_date":
                        schedule_date,
                },
            )

        # Keep it Draft. Purchasing reviews/submits through ERPNext.
        mr.insert()

        self.db_set(
            "material_request",
            mr.name,
            update_modified=False,
        )

        return {
            "material_request":
                mr.name,
            "created": True,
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
        if not math.isfinite(value) or not math.isfinite(scope_base_qty):
            frappe.throw("Dish Adjustment must be finite.")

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
