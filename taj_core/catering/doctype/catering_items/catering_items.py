# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import math
import frappe
from frappe.utils import flt
from frappe.model.document import Document


class CateringItems(Document):
    def validate(self):
        if not self.item_code:
            frappe.throw("Item Code is required.")
        item = frappe.get_doc("Item", self.item_code)
        item.check_permission("read")
        if item.disabled:
            frappe.throw("Item is disabled.")
        if not math.isfinite(flt(self.qty)) or flt(self.qty) <= 0:
            frappe.throw("Quantity must be finite and greater than zero.")
        if self.uom != item.stock_uom and not any(
            row.uom == self.uom and math.isfinite(flt(row.conversion_factor))
            and flt(row.conversion_factor) > 0 for row in item.uoms
        ):
            frappe.throw("UOM must have a valid conversion in Item.")
