import math

import frappe
from frappe.model.document import Document
from frappe.utils import flt


def _check_standard(name):
    disabled = frappe.db.get_value("Workstation", name, "disabled") if name else None
    if disabled is None:
        frappe.throw(f"Missing ERPNext Workstation: {name}.")
    if disabled:
        frappe.throw(f"ERPNext Workstation is disabled: {name}.")


def _capacity(doc):
    qty = flt(doc.capacity_qty)
    if not math.isfinite(qty) or qty <= 0:
        frappe.throw("Capacity / Run must be positive and finite.")
    if not doc.capacity_uom:
        frappe.throw("Capacity UOM is required.")
    whole = frappe.db.get_value("UOM", doc.capacity_uom, "must_be_whole_number")
    if whole is None:
        frappe.throw(f"Unknown capacity UOM: {doc.capacity_uom}.")
    if whole and not qty.is_integer():
        frappe.throw("Capacity must be a whole number for this UOM.")
    return qty, doc.capacity_uom


class CateringWorkstation(Document):
    def validate(self):
        previous = self.get_doc_before_save()
        if previous and previous.workstation != self.workstation:
            frappe.throw("The ERPNext Workstation cannot be replaced on a saved station.")
        # Legacy references may have no known capacity. Never guess a production load.
        if self.disabled and not self.capacity_qty and not self.capacity_uom:
            return
        if not self.disabled:
            _check_standard(self.workstation)
        _capacity(self)


def get_capacity(workstation, expected_uom=None):
    if not workstation:
        frappe.throw("Workstation is required.")
    if not frappe.db.exists("Catering Workstation", workstation):
        frappe.throw(f"Configure Catering Workstation for {workstation}.")
    doc = frappe.get_doc("Catering Workstation", workstation)
    doc.check_permission("read")
    if doc.disabled:
        frappe.throw(f"Catering Workstation is disabled: {workstation}.")
    _check_standard(doc.workstation)
    qty, uom = _capacity(doc)
    if expected_uom and uom != expected_uom:
        frappe.throw(f"{workstation}: capacity UOM must be {expected_uom}, not {uom}.")
    return qty, uom
