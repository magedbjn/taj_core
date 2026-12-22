import math
import frappe
from frappe.model.document import Document
from frappe.utils import flt


class CateringProductionProfile(Document):
    def validate(self):
        for field in ("driver_serving_qty", "driver_serving_for_qty", "driver_batch_qty",
                      "driver_pack_content_qty", "output_qty_per_batch", "duration_minutes"):
            value = flt(self.get(field))
            if not math.isfinite(value) or value < 0:
                frappe.throw(f"{self.meta.get_label(field)} must be finite and non-negative.")
        if self.is_default and not self.is_active:
            frappe.throw("An inactive profile cannot be the default.")
        if self.is_default and not self.dish:
            frappe.throw("A default profile requires a Catering Dish.")
        if self.is_default and self.dish:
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

    def on_update(self):
        if not self.is_default or not self.dish:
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
