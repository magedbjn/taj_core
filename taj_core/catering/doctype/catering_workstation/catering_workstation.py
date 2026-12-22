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
