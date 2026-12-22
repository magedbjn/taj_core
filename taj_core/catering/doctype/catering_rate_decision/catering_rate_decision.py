import math
import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime
from taj_core.catering.services.rate_evidence import recommend


class CateringRateDecision(Document):
    def before_submit(self):
        frappe.only_for("System Manager")
        if not (self.reason or "").strip():
            frappe.throw("Decision Reason is required.")
        item = frappe.get_doc("Item", self.item)
        item.check_permission("read")
        if item.disabled:
            frappe.throw("Item is disabled.")
        frappe.db.sql("SELECT name FROM `tabCatering Dish` WHERE name=%s FOR UPDATE", self.dish)
        dish = frappe.get_doc("Catering Dish", self.dish)
        dish.check_permission("write")
        self.uom = frappe.db.get_value("Item", self.item, "stock_uom")
        if (dish.production_mode != "No Kitchen" or dish.item_code != self.item
                or dish.serving_uom != self.uom or dish.serving_for_uom != "Person"
                or not dish.serving_for_qty or dish.serving_for_qty <= 0):
            frappe.throw("Only direct items with matching stock UOM and person ratio are supported.")
        self.current_rate = dish.serving_qty / dish.serving_for_qty
        if not math.isfinite(self.current_rate) or self.current_rate <= 0:
            frappe.throw("Current rate must be positive and finite.")
        target = frappe.get_doc("Catering Season", self.season)
        target.check_permission("read")
        if not target.end_date or not target.season_type:
            frappe.throw("Season type and end date are required.")
        seasons = frappe.get_list("Catering Season", filters={"season_type": target.season_type, "end_date": ["<=", target.end_date]}, pluck="name", limit_page_length=0)
        evidence = frappe.get_list("Catering Season Evidence", filters={"season": ["in", seasons], "item": self.item, "uom": self.uom, "docstatus": 1}, fields=["name", "season", "exposures", "issued_qty", "returned_qty", "returns_complete", "shortage_status", "approximate"], limit_page_length=0)
        result = recommend(evidence)
        self.recommended_rate = result["recommended_rate"]
        self.confidence = result["confidence"]
        self.evidence_snapshot = frappe.as_json({"records": evidence, "result": result})
        self.approved_rate = self.current_rate
        if self.decision in ("Accept", "Edit"):
            if self.recommended_rate is None:
                frappe.throw("Insufficient verified evidence for a rate change.")
            rate = self.recommended_rate if self.decision == "Accept" else self.edited_rate
            if rate is None or not math.isfinite(float(rate)) or float(rate) <= 0:
                frappe.throw("Approved rate must be positive and finite.")
            self.approved_rate = rate
        elif self.decision not in ("Reject", "Keep Current"):
            frappe.throw("Invalid decision.")
        self.approved_by = frappe.session.user
        self.approved_at = now_datetime()
        # Record approval only: master application requires version-safe recipe handling.

    def before_cancel(self):
        frappe.throw("Rate decisions are immutable. Create a new decision instead.")
