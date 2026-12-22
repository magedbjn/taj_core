# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint
from frappe.model.document import Document


class CateringEquipment(Document):
    def validate(self):
        if not (self.equipment_name_arabic or "").strip():
            frappe.throw("Equipment Name Arabic is required.")
        if not self.equipment_category:
            frappe.throw("Equipment Category is required.")
        if cint(self.total_qty) < 0:
            frappe.throw("Total Qty cannot be negative.")
