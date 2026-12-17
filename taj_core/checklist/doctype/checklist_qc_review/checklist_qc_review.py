import re
from hashlib import sha256
from html import escape

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, get_url_to_form

from taj_core.checklist.permissions import is_qc_reviewer


_RECORD_REVIEW = object()
_NON_CONFORMANCE_LINK = object()
_MUTATION_FIELDS = (
    "checklist_answer", "answer_row", "question_text", "company", "result",
    "notes", "evidence_photo", "review_key", "non_conformance", "owner", "creation",
)


def _reviewable_answer(name, *, for_update=False):
    if not is_qc_reviewer():
        frappe.throw(_("Only Quality users can record a checklist review."), frappe.PermissionError)

    doc = frappe.get_doc("Checklist Answer", name, for_update=for_update)
    doc.check_permission("read")
    if not cint(doc.qc_review_enabled) or doc.docstatus != 1 or doc.status != "Completed":
        frappe.throw(_("Quality review is available only for completed checklists that enable it."))

    return doc


def _validate_evidence(url):
    if not url:
        return
    if not url.startswith(("/private/files/", "/files/")):
        frappe.throw(_("Upload an image to this site before saving the review."))
    name = frappe.db.get_value("File", {"file_url": url, "owner": frappe.session.user}, "name")
    if not name:
        frappe.throw(_("The review image must be uploaded by the current user."))
    frappe.get_doc("File", name).check_permission("read")


class ChecklistQCReview(Document):
    def validate(self):
        if not self.is_new():
            previous = self.get_doc_before_save()
            for fieldname in _MUTATION_FIELDS:
                if fieldname == "non_conformance" and self.flags.nc_link_token is _NON_CONFORMANCE_LINK:
                    continue
                if cstr(self.get(fieldname)) != cstr(previous.get(fieldname)):
                    frappe.throw(_("A saved quality review cannot be edited. Add another observation."))
            return

        if self.flags.review_token is not _RECORD_REVIEW:
            frappe.throw(_("Record this observation from Checklist Answer."), frappe.PermissionError)

        answer = _reviewable_answer(self.checklist_answer)
        if answer.answer_by == frappe.session.user:
            frappe.throw(_("A different Quality user must review this checklist."), frappe.PermissionError)
        self.company = answer.company
        self.question_text = None
        if self.answer_row:
            source_row = next((row for row in answer.answer if row.name == self.answer_row), None)
            if not source_row:
                frappe.throw(_("The selected question does not belong to this checklist."))
            self.question_text = source_row.question

        self.notes = cstr(self.notes).strip()
        if self.result not in ("Pass", "Issue"):
            frappe.throw(_("Choose Pass or Issue."))
        if self.result == "Issue" and not self.notes:
            frappe.throw(_("Describe the issue before saving the review."))
        if self.non_conformance:
            frappe.throw(_("Create Non Conformance from a saved quality review."))
        _validate_evidence(self.evidence_photo)


@frappe.whitelist(methods=["POST"])
def record_review(checklist_answer, result, request_id, answer_row=None, notes=None, evidence_photo=None):
    answer = _reviewable_answer(checklist_answer, for_update=True)
    if not re.fullmatch(r"[0-9a-fA-F-]{16,64}", cstr(request_id)):
        frappe.throw(_("Invalid quality review request identifier."))

    key = sha256(f"{answer.name}|{frappe.session.user}|{request_id}".encode()).hexdigest()
    existing = frappe.db.get_value("Checklist QC Review", {"review_key": key}, "name")
    if existing:
        frappe.get_doc("Checklist QC Review", existing).check_permission("read")
        return existing

    review = frappe.get_doc({
        "doctype": "Checklist QC Review",
        "checklist_answer": answer.name,
        "answer_row": answer_row,
        "result": result,
        "notes": notes,
        "evidence_photo": evidence_photo,
        "review_key": key,
    })
    review.flags.review_token = _RECORD_REVIEW
    review.insert()
    return review.name


@frappe.whitelist(methods=["POST"])
def create_non_conformance(review_name, procedure):
    if not is_qc_reviewer():
        frappe.throw(_("Only Quality users can open a Non Conformance from a checklist."), frappe.PermissionError)
    answer_name = frappe.db.get_value("Checklist QC Review", review_name, "checklist_answer")
    if not answer_name:
        frappe.throw(_("Checklist quality review not found."), frappe.DoesNotExistError)
    answer = _reviewable_answer(answer_name, for_update=True)
    review = frappe.get_doc("Checklist QC Review", review_name, for_update=True)
    review.check_permission("write")
    if review.result != "Issue":
        frappe.throw(_("Only an issue observation can open a Non Conformance."))
    if review.non_conformance:
        frappe.get_doc("Non Conformance", review.non_conformance).check_permission("read")
        return review.non_conformance

    frappe.get_doc("Quality Procedure", procedure).check_permission("read")
    checklist_link = escape(get_url_to_form("Checklist Answer", answer.name), quote=True)
    subject = _("Checklist {0} - {1}").format(answer.name, review.question_text or _("Quality finding"))
    details = "<p>{0} <a href=\"{1}\">{2}</a></p><p>{3}</p>".format(
        escape(_("Source checklist")),
        checklist_link,
        escape(answer.name),
        escape(review.notes).replace("\n", "<br>"),
    )
    record = frappe.get_doc({
        "doctype": "Non Conformance",
        "subject": subject[:140],
        "procedure": procedure,
        "status": "Open",
        "details": details,
    })
    record.insert()
    review.flags.nc_link_token = _NON_CONFORMANCE_LINK
    review.non_conformance = record.name
    review.save()
    return record.name
