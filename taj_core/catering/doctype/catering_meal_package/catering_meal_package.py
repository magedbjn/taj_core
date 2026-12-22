# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import math
import frappe
from frappe.utils import cint, flt
from frappe.model.document import Document


class CateringMealPackage(Document):
    def validate(self):
        if not (self.package_name or "").strip():
            frappe.throw("Package Name is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
        if self.is_active and not self.items:
            frappe.throw("Active package requires at least one dish.")
        if self.is_active and self.meal_type and not frappe.db.get_value("Catering Meal Type", self.meal_type, "is_active"):
            frappe.throw("Meal Type must be active.")
        for row in self.items or []:
            if not row.dish:
                frappe.throw(f"Row {row.idx}: Dish is required.")
            dish = frappe.get_doc("Catering Dish", row.dish)
            dish.check_permission("read")
            if self.is_active and not dish.is_active:
                frappe.throw(f"Row {row.idx}: Dish must be active.")
            for field in ("serving_qty", "serving_for_qty", "qty_per_person"):
                value = flt(row.get(field))
                if not math.isfinite(value) or value < 0:
                    frappe.throw(f"Row {row.idx}: Invalid {field}.")
