import frappe
from frappe.model.document import Document
from frappe.utils import cint


class CateringServicePeriod(Document):
    def validate(self):
        if not (self.period_name or "").strip():
            frappe.throw("Period Name is required.")
        if self.period_type not in ("Day", "Week", "Hajj Day", "Ramadan Day", "Custom"):
            frappe.throw("Valid Period Type is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
