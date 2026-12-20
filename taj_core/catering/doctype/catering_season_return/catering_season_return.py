import math
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class CateringSeasonReturn(Document):
    def validate(self):
        if not self.items:
            frappe.throw(_("Add at least one return item."))
        for row in self.items:
            qty = flt(row.qty)
            if not math.isfinite(qty) or qty <= 0:
                frappe.throw(_("Row {0}: quantity must be positive.").format(row.idx))
            if row.return_type not in ("Operational Return", "Unissued Stock", "Waste or Damage"):
                frappe.throw(_("Row {0}: invalid return type.").format(row.idx))
            item = frappe.get_doc("Item", row.item)
            item.check_permission("read")
            factor = 1.0 if row.uom == item.stock_uom else next((flt(u.conversion_factor) for u in item.uoms if u.uom == row.uom), 0)
            if not math.isfinite(factor) or factor <= 0 or not math.isfinite(qty * factor):
                frappe.throw(_("Row {0}: invalid item UOM conversion.").format(row.idx))
            row.stock_uom = item.stock_uom
            row.conversion_factor = factor
            row.stock_qty = qty * factor
