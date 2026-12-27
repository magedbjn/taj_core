import math

import frappe
from frappe.model.document import Document
from frappe.utils import flt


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
            frappe.throw("The Catering Workstation name cannot be changed after saving.")
        # Legacy references may have no known capacity. Never guess a production load.
        if not self.capacity_qty and not self.capacity_uom:
            return
        _capacity(self)


def get_capacity(workstation, expected_uom=None, override=None):
    if not workstation:
        frappe.throw("Workstation is required.")
    if not frappe.db.exists("Catering Workstation", workstation):
        frappe.throw(f"Configure Catering Workstation for {workstation}.")
    doc = frappe.get_doc("Catering Workstation", workstation)
    doc.check_permission("read")
    if doc.disabled:
        frappe.throw(f"Catering Workstation is disabled: {workstation}.")
    if override is not None:
        from types import SimpleNamespace
        qty, uom = _capacity(SimpleNamespace(capacity_qty=override[0], capacity_uom=override[1]))
    else:
        qty, uom = _capacity(doc)
    if expected_uom and uom != expected_uom:
        frappe.throw(f"{workstation}: capacity UOM must be {expected_uom}, not {uom}.")
    return qty, uom


def get_dish_capacity(dish, expected_uom=None):
    """A dish-specific load takes precedence over an optional legacy station default."""
    def value(key):
        return dish.get(key) if isinstance(dish, dict) else getattr(dish, key, None)

    qty, uom = value("workstation_load_qty"), value("workstation_load_uom")
    if qty or uom:
        return get_capacity(value("default_workstation"), expected_uom, override=(qty, uom))
    return get_capacity(value("default_workstation"), expected_uom)
