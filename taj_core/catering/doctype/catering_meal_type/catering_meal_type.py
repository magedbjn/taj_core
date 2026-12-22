# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint
from frappe.model.document import Document


class CateringMealType(Document):
    def validate(self):
        if not (self.meal_type or "").strip():
            frappe.throw("Meal Type is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
