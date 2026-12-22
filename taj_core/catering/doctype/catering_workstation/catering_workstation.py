import math
import frappe
from frappe.model.document import Document
from frappe.utils import flt

class CateringWorkstation(Document):
    def validate(self):
        qty = flt(self.capacity_qty)
        if not math.isfinite(qty) or qty <= 0:
            frappe.throw("Capacity / Run must be positive and finite.")
        if frappe.db.get_value("UOM", self.capacity_uom, "must_be_whole_number") and not qty.is_integer():
            frappe.throw("Capacity must be a whole number for this UOM.")


def get_capacity(workstation, expected_uom=None):
    if not workstation:
        frappe.throw("Workstation is required.")
    name = frappe.db.get_value("Catering Workstation", {"workstation": workstation}, "name")
    if not name:
        frappe.throw(f"Configure Catering Workstation for {workstation}.")
    doc = frappe.get_doc("Catering Workstation", name)
    doc.check_permission("read")
    if doc.disabled:
        frappe.throw(f"Catering Workstation is disabled: {workstation}.")
    qty = flt(doc.capacity_qty)
    if not math.isfinite(qty) or qty <= 0 or not doc.capacity_uom:
        frappe.throw(f"Invalid capacity for {workstation}.")
    if expected_uom and doc.capacity_uom != expected_uom:
        frappe.throw(f"{workstation}: capacity UOM must be {expected_uom}, not {doc.capacity_uom}.")
    return qty, doc.capacity_uom
