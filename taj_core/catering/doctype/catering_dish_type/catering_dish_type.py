# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import cint


class CateringDishType(Document):
    def validate(self):
        if not (self.dish_type or "").strip():
            frappe.throw("Dish Type is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
        if self.is_active and self.default_row_type:
            active = frappe.db.get_value(
                "Catering Menu Row Type", self.default_row_type, "is_active"
            )
            if not cint(active):
                frappe.throw("Default Row Type must be active.")
