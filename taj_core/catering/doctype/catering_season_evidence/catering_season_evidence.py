import math
import frappe
from frappe.model.document import Document


class CateringSeasonEvidence(Document):
    def validate(self):
        frappe.get_doc('Catering Season', self.season).check_permission('read')
        frappe.get_doc('Item', self.item).check_permission('read')
        if not (self.source_reference or '').strip():
            frappe.throw('Source Reference is required.')
        if self.shortage_status not in ('Unknown', 'No Shortage', 'Shortage'):
            frappe.throw('Invalid shortage status.')
        if self.uom != frappe.db.get_value('Item', self.item, 'stock_uom'):
            frappe.throw('Use the item stock UOM.')
        if not self.exposures or not math.isfinite(float(self.exposures)) or self.exposures <= 0 or not float(self.exposures).is_integer():
            frappe.throw('Verified exposures must be positive.')
        if not all(math.isfinite(float(q or 0)) for q in (self.issued_qty, self.returned_qty)):
            frappe.throw('Quantities must be finite.')
        if not 0 <= self.returned_qty <= self.issued_qty or self.issued_qty <= 0:
            frappe.throw('Issued quantity must be positive and returns cannot exceed issues.')

    def before_submit(self):
        frappe.db.sql('SELECT name FROM `tabCatering Season` WHERE name=%s FOR UPDATE', self.season)
        if frappe.db.exists(self.doctype, {'season': self.season, 'item': self.item, 'docstatus': 1, 'name': ['!=', self.name]}):
            frappe.throw('Only one submitted evidence record per season and item is allowed.')
