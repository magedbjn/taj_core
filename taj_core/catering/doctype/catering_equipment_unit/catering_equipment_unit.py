# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import cint
from frappe.model.document import Document


class CateringEquipmentUnit(Document):
    def validate(self):
        if not self.equipment or not (self.serial_no or "").strip():
            frappe.throw("Equipment and Serial No are required.")
        if not cint(frappe.db.get_value("Catering Equipment", self.equipment, "has_serial_no")):
            frappe.throw("Equipment must support serial numbers.")
        if frappe.db.exists("Catering Equipment Unit", {
            "equipment": self.equipment, "serial_no": self.serial_no,
            "name": ["!=", self.name or ""],
        }):
            frappe.throw("Serial No already exists for this equipment.")
        if self.status == "Delivered" and not self.current_center:
            frappe.throw("Delivered equipment requires a center.")
        if self.status == "Available" and self.current_center:
            frappe.throw("Available equipment cannot have a current center.")
