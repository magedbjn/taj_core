import frappe
from frappe.utils import cint, format_datetime

from taj_core.checklist.permissions import is_qc_reviewer


def get_checklist_audit_reviews(checklist_answer):
    """Return only review evidence the current print user can read."""
    answer = frappe.get_doc("Checklist Answer", checklist_answer)
    answer.check_permission("read")
    answer.check_permission("print")
    if not cint(answer.qc_review_enabled) or answer.docstatus != 1 or answer.status != "Completed":
        return {"enabled": False, "available": False, "reviews": []}
    if not is_qc_reviewer() or not frappe.has_permission("Checklist QC Review", "read"):
        return {"enabled": True, "available": False, "reviews": []}
    reviews = frappe.get_list(
        "Checklist QC Review",
        filters={"checklist_answer": answer.name},
        fields=["name", "question_text", "result", "notes", "owner", "creation", "non_conformance"],
        order_by="creation asc",
        limit_page_length=0,
    )
    for review in reviews:
        review.reviewed_at = format_datetime(review.creation)
        if not review.non_conformance:
            continue
        if not frappe.db.exists("Non Conformance", review.non_conformance):
            review.non_conformance = None
            continue
        ticket = frappe.get_doc("Non Conformance", review.non_conformance)
        if ticket.has_permission("read"):
            review.ticket_status = ticket.status
        else:
            review.non_conformance = None
    return {"enabled": True, "available": True, "reviews": reviews}
