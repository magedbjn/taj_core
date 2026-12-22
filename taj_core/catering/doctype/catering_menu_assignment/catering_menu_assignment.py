# Copyright (c) 2026, Maged Bajandooh and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate

from taj_core.catering.services.menu_validation import require_menu


class CateringMenuAssignment(Document):
    def validate(self):
        if not (self.assignment_name or '').strip():
            frappe.throw(_('Assignment Name is required.'))
        if cint(self.sort_order) < 0:
            frappe.throw(_('Sort Order cannot be negative.'))
        if not self.valid_from or not self.valid_to:
            frappe.throw(_("Valid From and Valid To are required."))

        start = getdate(self.valid_from)
        end = getdate(self.valid_to)
        if start > end:
            frappe.throw(_("Valid From cannot be after Valid To."))

        if not self.is_active:
            return

        season = frappe.get_doc("Catering Season", self.catering_season)
        season.check_permission("read")
        if not season.is_active:
            frappe.throw(_("Cannot assign a menu to an inactive season."))
        if season.start_date and start < getdate(season.start_date):
            frappe.throw(_("Valid From cannot be before the season start."))
        if season.end_date and end > getdate(season.end_date):
            frappe.throw(_("Valid To cannot be after the season end."))

        center = frappe.get_doc("Catering Center", self.center)
        center.check_permission("read")
        if center.disabled:
            frappe.throw(_("Cannot assign a menu to a disabled center."))

        require_menu(self.catering_menu)
