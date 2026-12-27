# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import math
import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt

from taj_core.catering.doctype.catering_workstation.catering_workstation import get_capacity


class CateringPreparationMethod(Document):
    def validate(self):
        if not (self.preparation_method or "").strip():
            frappe.throw("Preparation Method is required.")
        if cint(self.sort_order) < 0:
            frappe.throw("Sort Order cannot be negative.")
        if self.is_active and self.default_dish_type:
            if not cint(frappe.db.get_value("Catering Dish Type", self.default_dish_type, "is_active")):
                frappe.throw("Default Dish Type must be active.")
        if self.is_active:
            stations = {row.workstation for row in self.materials or []}
            stations.add(self.default_workstation)
            for station in filter(None, stations):
                get_capacity(station)
        for row in self.materials or []:
            qty = flt(row.qty_per_person)
            if not math.isfinite(qty) or qty < 0:
                frappe.throw(f"Row {row.idx}: Qty Per Person must be finite and non-negative.")
            if cint(row.sort_order) < 0:
                frappe.throw(f"Row {row.idx}: Sort Order cannot be negative.")
            if qty > 0 and not row.uom:
                frappe.throw(f"Row {row.idx}: UOM is required for a positive quantity.")
            if row.material_item:
                item = frappe.get_doc("Item", row.material_item)
                item.check_permission("read")
                if self.is_active and item.disabled:
                    frappe.throw(f"Row {row.idx}: Material Item is disabled.")
            if self.is_active and row.operation:
                if not cint(frappe.db.get_value("Catering Operation", row.operation, "is_active")):
                    frappe.throw(f"Row {row.idx}: Operation must be active.")
