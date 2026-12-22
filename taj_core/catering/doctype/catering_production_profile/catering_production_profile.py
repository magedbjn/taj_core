import math
import frappe
from frappe.model.document import Document
from frappe.utils import flt


class CateringProductionProfile(Document):
    def validate(self):
        for field in ("driver_serving_qty", "driver_serving_for_qty", "driver_batch_qty",
                      "driver_pack_content_qty", "output_qty_per_batch", "duration_minutes",
                      "driver_purchase_content_qty", "driver_issue_content_qty"):
            value = flt(self.get(field))
            if not math.isfinite(value) or value < 0:
                frappe.throw(f"{self.meta.get_label(field)} must be finite and non-negative.")
        if not (self.profile_name or "").strip():
            frappe.throw("Profile Name is required.")
        if not math.isfinite(flt(self.temperature)):
            frappe.throw("Temperature must be finite.")
        if self.driver_serving_for_uom != "Person":
            frappe.throw("Driver serving basis must be Person.")
        for row in self.materials or []:
            for field in ("qty_per_batch", "purchase_content_qty", "issue_content_qty"):
                value = flt(row.get(field))
                if not math.isfinite(value) or value < 0:
                    frappe.throw(f"Row {row.idx}: {field} must be finite and non-negative.")
            if flt(row.qty_per_batch) <= 0 or not row.material_item or not row.uom:
                frappe.throw(f"Row {row.idx}: Material, positive batch quantity and UOM are required.")
            item = frappe.get_doc("Item", row.material_item)
            item.check_permission("read")
            if self.is_active and item.disabled:
                frappe.throw(f"Row {row.idx}: Material Item is disabled.")
        self.refresh_item_uoms()
        if self.is_default and not self.is_active:
            frappe.throw("An inactive profile cannot be the default.")
        if self.is_default and not self.dish:
            frappe.throw("A default profile requires a Catering Dish.")
        previous = self.get_doc_before_save()
        if previous and previous.dish != self.dish:
            frappe.throw("A saved Production Profile cannot be moved to another dish.")
        if self.is_default or (previous and previous.is_default):
            frappe.get_doc("Catering Dish", self.dish).check_permission("write")
        if flt(self.driver_serving_qty) <= 0 or flt(self.driver_serving_for_qty) <= 0:
            frappe.throw("Driver serving quantities must be greater than zero.")
        if flt(self.driver_batch_qty) <= 0:
            frappe.throw("Driver Qty per Full Batch must be greater than zero.")
        has_output_qty = flt(self.output_qty_per_batch) > 0
        has_output_uom = bool(self.output_uom)
        if has_output_qty != has_output_uom:
            frappe.throw("Set both Output Qty per Batch and Output UOM, or leave both blank until the batch yield is confirmed.")
        if self.driver_batch_uom != self.driver_serving_uom:
            if flt(self.driver_pack_content_qty) <= 0 or self.driver_pack_content_uom != self.driver_serving_uom:
                frappe.throw("When Driver Batch UOM differs from Driver UOM, set Driver Base Qty in 1 Batch UOM using the same Driver UOM.")

        if self.is_active:
            from taj_core.catering.services.calculation_engine import validate_profile_capacity
            try:
                validate_profile_capacity(self)
            except (ValueError, ArithmeticError) as exc:
                frappe.throw(str(exc))

    def refresh_item_uoms(self):
        from taj_core.catering.services.purchase_requirements import item_uom_ratio

        def resolve(doc, item_code, base, prefix="", child=False):
            item = frappe.get_doc("Item", item_code)
            item.check_permission("read")
            if self.is_active and item.disabled:
                frappe.throw(f"Disabled Item: {item.name}")
            for kind in ("purchase", "issue"):
                if child and not doc.get("include_in_" + kind):
                    continue
                field = prefix + kind
                target = (item.purchase_uom or item.stock_uom) if kind == "purchase" else (doc.get(field + "_uom") or item.stock_uom)
                doc.set(field + "_uom", target)
                doc.set(field + "_content_qty", float(item_uom_ratio(item, base, target)))
                doc.set(field + "_content_uom", base)

        try:
            if self.driver_item:
                resolve(self, self.driver_item, self.driver_serving_uom, "driver_")
            for row in self.materials or []:
                resolve(row, row.material_item, row.uom, child=True)
        except (ValueError, ArithmeticError) as exc:
            frappe.throw(str(exc))

    def on_update(self):
        if not self.dish:
            return
        if not self.is_default:
            self.clear_default_link()
            return
        # Keep one default profile per dish and make Dish setup/import easier.
        frappe.db.sql(
            """update `tabCatering Production Profile`
               set is_default = 0
             where dish = %s and name != %s and is_default = 1""",
            (self.dish, self.name),
        )
        frappe.db.set_value(
            "Catering Dish", self.dish,
            {
                "default_production_profile": self.name,
                "default_workstation": self.workstation,
                "default_temperature": flt(self.temperature),
                "default_duration_minutes": flt(self.duration_minutes),
            },
            update_modified=False,
        )

    def clear_default_link(self):
        if self.dish and frappe.db.get_value("Catering Dish", self.dish, "default_production_profile") == self.name:
            frappe.get_doc("Catering Dish", self.dish).check_permission("write")
            frappe.db.set_value("Catering Dish", self.dish, "default_production_profile", None)

    def on_trash(self):
        self.clear_default_link()
