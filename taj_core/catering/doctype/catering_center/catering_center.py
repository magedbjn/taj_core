import re
import math
import frappe
from frappe.model.document import Document
from frappe.utils import flt

class CateringCenter(Document):
    def validate(self):
        from taj_core.catering.services.menu_validation import require_menu
        old = self.get_doc_before_save()
        if self.catering_menu and (not old or old.catering_menu != self.catering_menu):
            require_menu(self.catering_menu)
        if self.center_color and not re.fullmatch(r"#[0-9a-fA-F]{6}", self.center_color):
            frappe.throw("Center Color must be a six-digit hex color.")
        from taj_core.catering.services.linked_demand import (
            uses_linked_demand,
        )
        from taj_core.catering.services.center_validation import (
            validate_linked_center,
        )

        if uses_linked_demand(self):
            try:
                validate_linked_center(self)
            except ValueError as exc:
                frappe.throw(str(exc))
        else:
            self._validate_clients()
            self._validate_buffets()
            self._validate_adjustments()
            self._validate_location_splits()
        if not self.disabled:
            self._validate_active_masters()
            for row in self.location_splits or []:
                if row.location and not frappe.db.get_value("Catering Location", row.location, "is_service_location"):
                    frappe.throw(f"Location Split Row #{row.idx}: Location must be a service location.")
        self.total_base_persons = sum(flt(r.base_persons) for r in (self.clients or []))
        self.total_buffet_persons = sum(flt(r.base_persons) for r in (self.buffets or []))
        if self.buffets and abs(flt(self.total_base_persons) - flt(self.total_buffet_persons)) > 0.0001:
            frappe.throw("Base Persons in Buffets must equal Base Persons in Clients.")

    def _validate_active_masters(self):
        checks = (
            ("clients", "client", "Catering Client", "disabled", True),
            ("buffets", "buffet", "Catering Buffet", "is_active", False),
            ("location_splits", "location", "Catering Location", "is_active", False),
        )
        for table, field, doctype, status_field, inactive_value in checks:
            for row in self.get(table) or []:
                name = row.get(field)
                if not name:
                    continue
                status = frappe.db.get_value(doctype, name, status_field)
                if status is None or bool(status) == inactive_value:
                    frappe.throw(
                        f"{doctype} {name} is missing or inactive (row {row.idx})."
                    )

    def _validate_clients(self):
        seen=set()
        for r in self.clients or []:
            if not r.client: frappe.throw(f"Client Row #{r.idx}: Client is required.")
            if flt(r.base_persons)<0: frappe.throw(f"Client Row #{r.idx}: Base Persons cannot be negative.")
            if r.client in seen: frappe.throw(f"Client Row #{r.idx}: Duplicate Client is not allowed.")
            seen.add(r.client)

    def _validate_buffets(self):
        seen=set()
        for r in self.buffets or []:
            if not r.buffet: frappe.throw(f"Buffet Row #{r.idx}: Buffet is required.")
            if flt(r.base_persons)<0: frappe.throw(f"Buffet Row #{r.idx}: Base Persons cannot be negative.")
            if r.buffet in seen: frappe.throw(f"Buffet Row #{r.idx}: Duplicate Buffet is not allowed.")
            seen.add(r.buffet)

    def _validate_adjustments(self):
        keys=set(); clients={r.client for r in self.clients or []}; buffets={r.buffet for r in self.buffets or []}
        for r in self.attendance_adjustments or []:
            if r.scope=='Client' and r.client not in clients: frappe.throw(f"Adjustment Row #{r.idx}: Client must exist in the Clients table.")
            if r.scope=='Buffet' and r.buffet not in buffets: frappe.throw(f"Adjustment Row #{r.idx}: Buffet must exist in the Buffets table.")
            if r.adjustment_type=='Factor %' and flt(r.value)<0: frappe.throw(f"Adjustment Row #{r.idx}: Factor % cannot be negative.")
            if r.adjustment_type=='Fixed Persons' and flt(r.value)<0: frappe.throw(f"Adjustment Row #{r.idx}: Fixed Persons cannot be negative.")
            key=(r.service_period or '',r.meal_type or '',r.scope or '',r.client or '',r.buffet or '')
            if key in keys: frappe.throw(f"Adjustment Row #{r.idx}: Duplicate adjustment target for the same Service Period / Meal Type.")
            keys.add(key)

    def _validate_location_splits(self):
        groups={}
        seen=set()
        for r in self.location_splits or []:
            if not r.location: frappe.throw(f"Location Split Row #{r.idx}: Location is required.")
            target=(r.service_period or '',r.meal_type or '',r.location)
            if target in seen: frappe.throw(f"Location Split Row #{r.idx}: Duplicate location for the same period and meal.")
            seen.add(target)
            if not math.isfinite(flt(r.percent)) or flt(r.percent)<=0 or flt(r.percent)>100: frappe.throw(f"Location Split Row #{r.idx}: Percent must be finite and greater than zero, up to 100.")
            key=(r.service_period or '',r.meal_type or '')
            groups[key]=groups.get(key,0)+flt(r.percent)
        for key,total in groups.items():
            if abs(total-100)>0.0001: frappe.throw(f"Location Split for {key[0] or 'All Periods'} / {key[1] or 'All Meals'} must total 100%.")
