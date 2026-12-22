# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate


class CateringSeason(Document):
    def validate(self):
        if not (self.season_name or '').strip():
            frappe.throw(_('Season Name is required.'))
        if cint(self.sort_order) < 0 or cint(self.hijri_year) < 0:
            frappe.throw(_('Sort Order and Hijri Year cannot be negative.'))
        start = getdate(self.start_date) if self.start_date else None
        end = getdate(self.end_date) if self.end_date else None
        if start and end and start > end:
            frappe.throw(_("Start Date cannot be after End Date."))

        sequences = set()
        for row in self.service_days or []:
            if not row.service_period:
                frappe.throw(_('Row {0}: Service Period is required.').format(row.idx))
            sequence = cint(row.sequence)
            if sequence <= 0:
                frappe.throw(_("Row {0}: Sequence must be positive.").format(row.idx))
            if sequence in sequences:
                frappe.throw(_("Row {0}: Duplicate sequence.").format(row.idx))
            sequences.add(sequence)

            if row.gregorian_date:
                day = getdate(row.gregorian_date)
                if (start and day < start) or (end and day > end):
                    frappe.throw(_("Row {0}: Date is outside the season.").format(row.idx))

            if row.hijri_day and not 1 <= cint(row.hijri_day) <= 30:
                frappe.throw(_("Row {0}: Hijri Day must be between 1 and 30.").format(row.idx))

            if self.is_active and row.enabled and row.service_period:
                if frappe.db.get_value("Catering Service Period", row.service_period, "disabled"):
                    frappe.throw(_("Row {0}: Service Period is disabled.").format(row.idx))
