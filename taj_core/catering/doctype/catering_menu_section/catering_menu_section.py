# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint
from frappe.model.document import Document


class CateringMenuSection(Document):
    def validate(self):
        if not (self.section or "").strip():
            frappe.throw("Section is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
