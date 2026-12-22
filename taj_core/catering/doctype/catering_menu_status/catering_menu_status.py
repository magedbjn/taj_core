# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import re
import frappe
from frappe.utils import cint
from frappe.model.document import Document


class CateringMenuStatus(Document):
    def validate(self):
        if not (self.menu_status or "").strip():
            frappe.throw("Menu Status is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
        if self.is_editable and self.lock_editing:
            frappe.throw("Is Editable and Lock Editing cannot both be enabled.")
        if self.status_color and not re.fullmatch(r"#[0-9a-fA-F]{6}", self.status_color):
            frappe.throw("Status Color must be a six-digit hex color.")
