import frappe
from frappe.model.document import Document


class CateringOperation(Document):
    def validate(self):
        if not (self.operation_name or "").strip():
            frappe.throw("Operation Name is required.")
        if not self.operation_type:
            frappe.throw("Operation Type is required.")
