# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint
from frappe.model.document import Document


class CateringMenuLineRole(Document):
    def validate(self):
        if not (self.line_role or "").strip():
            frappe.throw("Line Role is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
        if self.is_active and self.default_row_type:
            if not cint(frappe.db.get_value(
                "Catering Menu Row Type", self.default_row_type, "is_active"
            )):
                frappe.throw("Default Row Type must be active.")
