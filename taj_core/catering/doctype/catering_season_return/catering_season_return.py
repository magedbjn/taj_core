import math
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate


class CateringSeasonReturn(Document):
    def validate(self):
        season = frappe.get_doc('Catering Season', self.season)
        season.check_permission('read')
        if season.start_date and getdate(self.posting_date) < getdate(season.start_date):
            frappe.throw(_('Return Date cannot precede the season start.'))
        for doctype, name in (('Catering Center', self.center), ('Catering Client', self.client)):
            if name:
                frappe.get_doc(doctype, name).check_permission('read')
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
            if not row.uom or not item.stock_uom:
                frappe.throw(_('Row {0}: UOM and Stock UOM are required.').format(row.idx))
            matches = [flt(u.conversion_factor) for u in item.uoms if u.uom == row.uom]
            if row.uom != item.stock_uom and len(matches) != 1:
                frappe.throw(_('Row {0}: missing or ambiguous UOM conversion.').format(row.idx))
            factor = 1.0 if row.uom == item.stock_uom else matches[0]
            if not math.isfinite(factor) or factor <= 0 or not math.isfinite(qty * factor):
                frappe.throw(_("Row {0}: invalid item UOM conversion.").format(row.idx))
            row.stock_uom = item.stock_uom
            row.conversion_factor = factor
            row.stock_qty = qty * factor
