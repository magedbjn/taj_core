import math
import frappe
from frappe.model.document import Document
from frappe.utils import flt


PROCESS_ALIASES = {
    "": "No Kitchen",
    "Preparation": "Preparation Only",
}
WORKSTATION_PROCESSES = {"Heat / Reheat", "Cook / Steam", "Batch Cook"}
RECIPE_METHODS = {"Full Batch", "Main Material Output", "Total Recipe Load"}


class CateringDish(Document):
    def validate(self):
        for field in ("serving_qty", "serving_for_qty", "expected_increase_percent",
                      "workstation_load_qty", "handling_content_qty",
                      "output_container_capacity_qty", "batch_output_qty_per_batch",
                      "purchase_pack_qty", "issue_conversion_qty"):
            if not math.isfinite(flt(self.get(field))):
                frappe.throw(f"{self.meta.get_label(field)} must be finite.")
        for row in self.materials or []:
            for field in ("qty", "for_qty", "full_batch_qty", "full_batch_content_qty",
                          "purchase_pack_qty", "issue_conversion_qty", "qty_per_output"):
                if not math.isfinite(flt(row.get(field))):
                    frappe.throw(f"Recipe Material Row {row.idx}: {row.meta.get_label(field)} must be finite.")
        if self.production_mode == "Batch Cook" and self.default_production_profile:
            profile = frappe.get_doc("Catering Production Profile", self.default_production_profile)
            if not profile.is_active:
                frappe.throw("Default Production Profile must be active.")
            if profile.dish and profile.dish != self.name:
                frappe.throw("Default Production Profile belongs to another dish.")
        if self.production_mode == "Batch Cook" and "[HISTORICAL RECIPE PENDING]" in (self.cooking_instructions or ""):
            self._normalize_process()
            self._set_defaults_and_compatibility()
            if not self.materials:
                frappe.throw("Historical recipe requires materials.")
            for row in self.materials:
                if not row.material_item or not row.uom or not math.isfinite(flt(row.qty)) or flt(row.qty) <= 0:
                    frappe.throw("Invalid historical recipe material.")
                if row.calculation_basis != "Per Person" or flt(row.for_qty) != 1 or row.for_uom != "Person":
                    frappe.throw("Historical recipe must retain per-person rates.")
            return
        self._normalize_process()
        self._migrate_legacy_inline_batch_driver()
        self._normalize_simplified_inputs()
        self._set_defaults_and_compatibility()
        self._validate_serving()
        self._validate_packaging()
        self._validate_kitchen()

    def _normalize_process(self):
        self.production_mode = PROCESS_ALIASES.get(self.production_mode or "", self.production_mode or "No Kitchen")
        self.dish_flow = "Direct Item" if self.production_mode == "No Kitchen" else "Produced Dish"

    def _main_driver_rows(self):
        return [row for row in (self.materials or []) if (row.material_role or "") == "Main Driver"]

    def _migrate_legacy_inline_batch_driver(self):
        """Convert the v5.3 inline driver fields to the v5.4 recipe-table model.

        The legacy fields remain hidden for backward compatibility. Existing Batch Cook
        records therefore migrate on save without losing their prior setup.
        """
        if self.production_mode != "Batch Cook" or self.default_production_profile:
            return
        if self._main_driver_rows() or not self.batch_driver_item:
            return

        row = self.append("materials", {})
        row.material_item = self.batch_driver_item
        row.material_role = "Main Driver"
        row.calculation_basis = "Per Person"
        row.qty = flt(self.serving_qty)
        row.uom = self.serving_uom
        row.for_qty = flt(self.serving_for_qty) or 1
        row.for_uom = self.serving_for_uom or "Person"
        row.full_batch_qty = flt(self.batch_driver_qty)
        row.full_batch_uom = self.batch_driver_uom
        row.full_batch_content_qty = flt(self.batch_driver_content_qty)
        row.full_batch_content_uom = self.batch_driver_content_uom

        row.include_in_purchase = int(flt(self.purchase_required) if self.purchase_required is not None else 1)
        row.purchase_uom = self.purchase_uom
        row.purchase_pack_qty = flt(self.purchase_pack_qty)
        row.purchase_pack_content_uom = self.purchase_pack_content_uom
        row.purchase_rounding = self.purchase_rounding or "Exact"

        row.include_in_warehouse_issue = int(flt(self.issue_required) if self.issue_required is not None else 1)
        row.issue_uom = self.issue_uom
        row.issue_conversion_qty = flt(self.issue_conversion_qty)
        row.issue_conversion_uom = self.issue_conversion_uom
        row.issue_rounding = self.issue_rounding or "Exact"

    def _sync_legacy_inline_batch_driver(self):
        if self.production_mode != "Batch Cook" or self.default_production_profile:
            return
        drivers = self._main_driver_rows()
        if len(drivers) != 1:
            return
        row = drivers[0]
        self.batch_driver_item = row.material_item
        self.serving_qty = flt(row.qty)
        self.serving_uom = row.uom
        self.serving_for_qty = flt(row.for_qty) or 1
        self.serving_for_uom = row.for_uom or "Person"
        self.batch_driver_qty = flt(row.full_batch_qty)
        self.batch_driver_uom = row.full_batch_uom
        self.batch_driver_content_qty = flt(row.full_batch_content_qty)
        self.batch_driver_content_uom = row.full_batch_content_uom

        # Keep hidden v5.3 purchase/issue fields aligned with the Main Driver.
        self.purchase_required = int(flt(row.include_in_purchase) if row.include_in_purchase is not None else 1)
        self.purchase_uom = row.purchase_uom
        self.purchase_pack_qty = flt(row.purchase_pack_qty)
        self.purchase_pack_content_uom = row.purchase_pack_content_uom
        self.purchase_rounding = row.purchase_rounding or "Exact"
        self.issue_required = int(flt(row.include_in_warehouse_issue) if row.include_in_warehouse_issue is not None else 1)
        self.issue_uom = row.issue_uom
        self.issue_conversion_qty = flt(row.issue_conversion_qty)
        self.issue_conversion_uom = row.issue_conversion_uom
        self.issue_rounding = row.issue_rounding or "Exact"

    def _normalize_simplified_inputs(self):
        """Fill redundant technical fields so the form can stay small.

        v6.0 asks users for the operational value once and derives technical fields. Content UOMs
        and calculation bases are inferred from the visible base UOM / material type.
        Legacy fields remain in the schema for migration and report compatibility.
        """
        # Simple dishes: the serving UOM is the base UOM for purchase, issue,
        # handling and output conversions.
        if self.production_mode != "Batch Cook":
            if self.purchase_required:
                self.purchase_uom = self.purchase_uom or self.serving_uom
                self.purchase_pack_content_uom = self.serving_uom
            if self.issue_required:
                self.issue_uom = self.issue_uom or self.serving_uom
                self.issue_conversion_uom = self.serving_uom

            if self.production_mode == "Heat / Reheat":
                self.input_qtyuom_same_as_output = 1
                self.handling_content_uom = self.serving_uom
                self.workstation_load_uom = self.handling_uom
                if self.handling_uom:
                    self.output_uom = self.handling_uom
            elif self.production_mode == "Cook / Steam":
                self.output_container_capacity_uom = self.serving_uom
                self.workstation_load_uom = self.output_uom
            elif self.production_mode == "Preparation Only":
                self.output_container_capacity_uom = self.serving_uom
            return

        # Batch Cook uses one visible Recipe Method instead of multiple technical
        # switches. Legacy v5.x records are inferred automatically.
        if self.recipe_method not in RECIPE_METHODS:
            self.recipe_method = "Total Recipe Load" if (self.batch_policy or "") == "Partial Batch Allowed" else "Full Batch"

        # Keep the hidden legacy field synchronized for old reports/data.
        self.batch_policy = "Full Batch Only" if self.recipe_method == "Full Batch" else "Partial Batch Allowed"

        rows = list(self.materials or [])
        drivers = self._main_driver_rows()
        if rows and not drivers:
            rows[0].material_role = "Main Driver"
            drivers = [rows[0]]

        per_person_recipe = self.recipe_method in {"Main Material Output", "Total Recipe Load"}
        operational_rounding = self.recipe_method == "Total Recipe Load"

        if self.recipe_method == "Full Batch":
            self.workstation_load_qty = 0
            self.workstation_load_uom = None
        elif self.recipe_method == "Main Material Output":
            self.workstation_load_uom = self.output_uom
        elif self.recipe_method == "Total Recipe Load":
            # The output capacity uses the same explicitly selected load unit.
            self.output_container_capacity_uom = self.workstation_load_uom

        for row in rows:
            row.material_role = row.material_role or "Dependent"
            row.purchase_rounding = row.purchase_rounding or ("Nearest Whole" if operational_rounding else "Exact")
            row.issue_rounding = row.issue_rounding or ("Nearest Whole" if operational_rounding else "Exact")

            if per_person_recipe:
                # Nasi Putih / Chicken Rendang families: truthful per-person demand.
                row.calculation_basis = "Per Person"
                row.for_qty = flt(row.for_qty) or 1
                row.for_uom = "Person"
            elif row.material_role == "Main Driver":
                # Kabsa family: the driver is per person and fixes Full Batch runs.
                row.calculation_basis = "Per Person"
                row.for_qty = flt(row.for_qty) or 1
                row.for_uom = "Person"
                row.full_batch_uom = row.full_batch_uom or row.uom
                if row.full_batch_uom == row.uom:
                    row.full_batch_content_qty = 0
                    row.full_batch_content_uom = row.uom
                elif flt(row.full_batch_content_qty) > 0:
                    row.full_batch_content_uom = row.uom
            else:
                # Full Batch: dependent materials are quantities per whole batch.
                row.calculation_basis = "Per Full Batch"
                row.for_qty = 1
                row.for_uom = None

            # Purchase / issue base content UOM is always the material UOM.
            if int(flt(row.include_in_purchase) if row.include_in_purchase is not None else 1):
                row.purchase_uom = row.purchase_uom or row.uom
                row.purchase_pack_content_uom = row.uom
                # Avoid asking for the same Carton->Piece conversion twice on a
                # Main Driver when Batch UOM and Purchase UOM are the same.
                if (
                    row.material_role == "Main Driver"
                    and row.purchase_uom == row.full_batch_uom
                    and flt(row.purchase_pack_qty) <= 0
                    and flt(row.full_batch_content_qty) > 0
                ):
                    row.purchase_pack_qty = flt(row.full_batch_content_qty)

            if int(flt(row.include_in_warehouse_issue) if row.include_in_warehouse_issue is not None else 1):
                row.issue_uom = row.issue_uom or row.uom
                row.issue_conversion_uom = row.uom
                if (
                    row.material_role == "Main Driver"
                    and row.issue_uom == row.full_batch_uom
                    and flt(row.issue_conversion_qty) <= 0
                    and flt(row.full_batch_content_qty) > 0
                ):
                    row.issue_conversion_qty = flt(row.full_batch_content_qty)

    def _set_defaults_and_compatibility(self):
        self.purchase_required = 1 if self.purchase_required is None else self.purchase_required
        self.issue_required = 1 if self.issue_required is None else self.issue_required
        self.serving_for_qty = flt(self.serving_for_qty) or 1
        self.serving_for_uom = self.serving_for_uom or "Person"
        self.expected_increase_percent = flt(self.expected_increase_percent)
        self.purchase_rounding = self.purchase_rounding or "Exact"
        self.issue_rounding = self.issue_rounding or "Exact"
        self.output_full_units_only = 1 if self.output_full_units_only is None else self.output_full_units_only

        # A Production Profile is optional for Batch Cook. Use it only when the same
        # dish needs variant-specific recipes (for example different chicken sizes).
        if self.production_mode == "Batch Cook" and self.default_production_profile:
            profile = frappe.db.get_value(
                "Catering Production Profile",
                self.default_production_profile,
                ["workstation", "temperature", "duration_minutes"],
                as_dict=True,
            ) or {}
            self.default_workstation = profile.get("workstation") or self.default_workstation
            self.default_temperature = flt(profile.get("temperature"))
            self.default_duration_minutes = flt(profile.get("duration_minutes"))

        if self.production_mode == "Batch Cook":
            # v5.4 uses output_uom as the single user-facing final output unit.
            if not self.output_uom and self.batch_output_uom:
                self.output_uom = self.batch_output_uom
            if flt(self.batch_output_qty_per_batch) > 0 and self.output_uom:
                self.batch_output_uom = self.output_uom
            self._sync_legacy_inline_batch_driver()

        # Keep c2/legacy fields synchronized but hidden from users.
        if self.production_mode != "Batch Cook":
            self.default_qty_per_person = (
                flt(self.serving_qty) / self.serving_for_qty
                if self.serving_for_uom == "Person" else 0
            )
            self.default_uom = self.serving_uom
        self.requires_kitchen = 0 if self.production_mode == "No Kitchen" else 1
        self.requires_workstation = 1 if self.default_workstation and self.production_mode in WORKSTATION_PROCESSES else 0
        self.generate_as_row_type = "Item" if self.production_mode == "No Kitchen" else "New Item"
        if self.input_qtyuom_same_as_output and self.handling_uom:
            self.output_uom = self.handling_uom

    def _validate_serving(self):
        if flt(self.expected_increase_percent) < 0:
            frappe.throw("Expected Increase % cannot be negative.")
        if self.production_mode == "Batch Cook":
            # Batch Cook demand is defined by the Main Driver material row.
            return
        if flt(self.serving_qty) <= 0:
            frappe.throw("Serving Qty must be greater than zero.")
        if flt(self.serving_for_qty) <= 0:
            frappe.throw("Serving For Qty must be greater than zero.")
        if not self.serving_uom or not self.serving_for_uom:
            frappe.throw("Serving UOM and For UOM are required.")
        if self.serving_for_uom != "Person":
            frappe.throw("Current serving denominator must be Person.")

    def _validate_packaging_pair(self, label, base_uom, target_uom, content_qty, content_uom):
        if target_uom and target_uom != base_uom:
            if flt(content_qty) <= 0 or content_uom != base_uom:
                frappe.throw(
                    f"{label}: when {label} UOM differs from the base UOM, set the base quantity contained in one {label} UOM and use the same base UOM as Content UOM."
                )

    def _validate_material_packaging(self, row):
        from taj_core.catering.services.purchase_requirements import item_uom_ratio

        item = frappe.get_doc("Item", row.material_item)
        item.check_permission("read")
        if item.disabled:
            frappe.throw(f"Disabled recipe material: {item.name}")
        try:
            if int(flt(row.include_in_purchase) if row.include_in_purchase is not None else 1):
                row.purchase_uom = item.purchase_uom or item.stock_uom
                row.purchase_pack_qty = float(item_uom_ratio(item, row.uom, row.purchase_uom))
                row.purchase_pack_content_uom = row.uom
            if int(flt(row.include_in_warehouse_issue) if row.include_in_warehouse_issue is not None else 1):
                row.issue_uom = row.issue_uom or row.uom
                row.issue_conversion_qty = float(item_uom_ratio(item, row.uom, row.issue_uom))
                row.issue_conversion_uom = row.uom
        except (ValueError, ArithmeticError) as exc:
            frappe.throw(str(exc))

    def _validate_packaging(self):
        if self.production_mode == "Batch Cook":
            return
        from taj_core.catering.services.purchase_requirements import item_uom_ratio

        if not self.purchase_required and not self.issue_required:
            return
        item = frappe.get_doc("Item", self.item_code)
        item.check_permission("read")
        if item.disabled:
            frappe.throw(f"Disabled Item: {item.name}")
        try:
            if self.purchase_required:
                self.purchase_uom = item.purchase_uom or item.stock_uom
                self.purchase_pack_qty = float(item_uom_ratio(item, self.serving_uom, self.purchase_uom))
                self.purchase_pack_content_uom = self.serving_uom
            if self.issue_required:
                self.issue_uom = self.issue_uom or item.stock_uom
                self.issue_conversion_qty = float(item_uom_ratio(item, self.serving_uom, self.issue_uom))
                self.issue_conversion_uom = self.serving_uom
        except (ValueError, ArithmeticError) as exc:
            frappe.throw(str(exc))

    def _validate_batch_output(self):
        if flt(self.batch_person_capacity) < 0:
            frappe.throw("Approx. Persons / Full Batch cannot be negative.")
        exact_qty = flt(self.batch_output_qty_per_batch)
        if exact_qty > 0 and not self.output_uom:
            frappe.throw("Exact Output Qty / Full Batch requires Output UOM.")
        if flt(self.output_person_capacity) > 0 and not self.output_uom:
            frappe.throw("Approx. Persons / Output UOM requires Output UOM.")
        if flt(self.output_approx_weight_qty) > 0:
            if not self.output_uom:
                frappe.throw("Approx. Cooked Weight / Output UOM requires Output UOM.")
            if not self.output_approx_weight_uom:
                frappe.throw("Cooked Weight UOM is required when Approx. Cooked Weight is entered.")

    def _validate_kitchen(self):
        mode = self.production_mode
        if mode == "No Kitchen":
            self.default_workstation = None
            self.workstation_load_qty = 0
            self.workstation_load_uom = None
            self.default_temperature = 0
            self.default_duration_minutes = 0
            self.default_production_profile = None
            return

        if mode == "Preparation Only":
            self.default_workstation = None
            self.workstation_load_qty = 0
            self.workstation_load_uom = None

        # Pending historical reheat: allow master entry, not operational planning.
        if (mode == "Heat / Reheat" and "[CAPACITY PENDING]" in (self.cooking_instructions or "")
                and not self.default_workstation and not flt(self.workstation_load_qty)
                and not self.handling_uom and not flt(self.handling_content_qty)):
            return

        # Central equipment capacity is authoritative; legacy fields are derived.
        from taj_core.catering.doctype.catering_workstation.catering_workstation import get_capacity
        if mode in {"Heat / Reheat", "Cook / Steam"}:
            expected = self.handling_uom if mode == "Heat / Reheat" else self.output_uom
            self.workstation_load_qty, self.workstation_load_uom = get_capacity(self.default_workstation, expected)
            if not self.default_workstation:
                frappe.throw(f"{mode} requires a Workstation.")
            if flt(self.workstation_load_qty) <= 0 or not self.workstation_load_uom:
                frappe.throw(f"{mode} requires Load Capacity / Run and Load UOM.")

        if mode == "Heat / Reheat":
            if not self.handling_uom or flt(self.handling_content_qty) <= 0 or not self.handling_content_uom:
                frappe.throw("Heat / Reheat requires Handling UOM and its content quantity.")
            if self.handling_content_uom != self.serving_uom:
                frappe.throw("Handling Content UOM must match Serving UOM.")
            if self.workstation_load_uom != self.handling_uom:
                frappe.throw("For Heat / Reheat, Load UOM must match Handling UOM.")

        if mode == "Batch Cook":
            self._validate_batch_output()
            if self.default_production_profile:
                return
            if not self.default_workstation:
                frappe.throw("Batch Cook requires a Workstation.")

            method = self.recipe_method if self.recipe_method in RECIPE_METHODS else (
                "Total Recipe Load" if (self.batch_policy or "") == "Partial Batch Allowed" else "Full Batch"
            )
            self.recipe_method = method
            if method in {"Main Material Output", "Total Recipe Load"}:
                self.workstation_load_qty, self.workstation_load_uom = get_capacity(self.default_workstation)
            self.batch_policy = "Full Batch Only" if method == "Full Batch" else "Partial Batch Allowed"

            drivers = self._main_driver_rows()
            if len(drivers) != 1:
                frappe.throw("Batch Cook requires exactly one Main Driver material in Recipe / Materials.")
            driver = drivers[0]
            if not driver.material_item:
                frappe.throw("Main Driver requires Material Item.")
            if flt(driver.qty) <= 0 or not driver.uom:
                frappe.throw("Main Driver requires Qty and UOM.")
            if flt(driver.for_qty) <= 0 or (driver.for_uom or "Person") != "Person":
                frappe.throw("Main Driver requires a valid Per Person rule.")

            if method == "Total Recipe Load":
                if not self.workstation_load_uom or not math.isfinite(flt(self.workstation_load_qty)) or flt(self.workstation_load_qty) <= 0:
                    frappe.throw("Total Recipe Load requires a positive capacity and explicit Load UOM.")
                for material in self.materials or []:
                    if material.uom != self.workstation_load_uom:
                        factor = flt(material.get("recipe_load_conversion_factor"))
                        if not math.isfinite(factor) or factor <= 0 or material.get("recipe_load_conversion_uom") != self.workstation_load_uom:
                            frappe.throw("Verified material load conversion is required.")
                if not self.output_uom or flt(self.output_container_capacity_qty) <= 0:
                    frappe.throw("Total Recipe Load requires Output UOM and Recipe Load / Output UOM.")
                for row in self.materials or []:
                    if not row.material_item or flt(row.qty) <= 0 or not row.uom:
                        frappe.throw(f"Recipe Material {row.material_item or ''}: Item, Qty and UOM are required.")
                    row.calculation_basis = "Per Person"
                    row.for_qty = flt(row.for_qty) or 1
                    row.for_uom = "Person"
                    self._validate_material_packaging(row)
                self._sync_legacy_inline_batch_driver()
                return

            if method == "Main Material Output":
                if not self.output_uom:
                    frappe.throw("Main Material Output requires Output UOM.")
                if flt(driver.qty_per_output) <= 0:
                    frappe.throw("Main Material Output requires Main Driver Qty / Output UOM.")
                if flt(self.workstation_load_qty) <= 0:
                    frappe.throw("Main Material Output requires Workstation Capacity / Run.")
                if self.workstation_load_uom != self.output_uom:
                    from taj_core.catering.services.calculation_engine import _verified_recipe_load
                    for material in self.materials or []:
                        _verified_recipe_load(material, flt(material.qty), material.uom, self.workstation_load_uom)
                for row in self.materials or []:
                    if not row.material_item or flt(row.qty) <= 0 or not row.uom:
                        frappe.throw(f"Recipe Material {row.material_item or ''}: Item, Qty and UOM are required.")
                    row.calculation_basis = "Per Person"
                    row.for_qty = flt(row.for_qty) or 1
                    row.for_uom = "Person"
                    if flt(row.qty_per_output) < 0:
                        frappe.throw(f"Recipe Material {row.material_item or ''}: Qty / Output UOM cannot be negative.")
                    self._validate_material_packaging(row)
                self._sync_legacy_inline_batch_driver()
                return

            # Full Batch recipe (Kabsa family).
            if flt(driver.full_batch_qty) <= 0 or not driver.full_batch_uom:
                frappe.throw("Full Batch requires Main Driver Qty / Full Batch and Full Batch UOM.")
            if driver.full_batch_uom != driver.uom and flt(driver.full_batch_content_qty) > 0:
                if driver.full_batch_content_uom != driver.uom:
                    frappe.throw("Main Driver Full Batch Content UOM must match Main Driver UOM when a conversion is entered.")
            self._validate_material_packaging(driver)

            for row in self.materials or []:
                if row is driver or (driver.name and row.name == driver.name):
                    continue
                if not row.material_item or flt(row.qty) <= 0 or not row.uom:
                    frappe.throw(f"Recipe Material {row.material_item or ''}: Item, Qty and UOM are required.")
                row.calculation_basis = "Per Full Batch"
                row.for_qty = 1
                row.for_uom = None
                self._validate_material_packaging(row)
            from taj_core.catering.services.calculation_engine import validate_inline_full_batch_capacity
            validate_inline_full_batch_capacity(self)
            self._sync_legacy_inline_batch_driver()
            return

        # Preparation and Cook/Steam usually need a final output unit such as Chafing Dish.
        output_needed = mode in {"Preparation Only", "Cook / Steam"} or (mode == "Heat / Reheat" and not self.input_qtyuom_same_as_output)
        if output_needed:
            if not self.output_uom or flt(self.output_container_capacity_qty) <= 0 or not self.output_container_capacity_uom:
                frappe.throw(f"{mode} requires Output UOM and Base Qty in 1 Output UOM.")
            if self.output_container_capacity_uom != self.serving_uom:
                frappe.throw("Output Content UOM must match Serving UOM for simple dishes.")
        if mode == "Cook / Steam" and self.workstation_load_uom != self.output_uom:
            frappe.throw("For Cook / Steam, Load UOM must match Output UOM (e.g. Chafing Dish).")

    @frappe.whitelist()
    def preview_calculation(self, person_qty=None):
        from taj_core.catering.services.calculation_engine import calculate_dish_doc
        return calculate_dish_doc(self, person_qty=flt(person_qty or self.test_person_qty or 1))
