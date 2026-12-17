import frappe
from frappe import _
from frappe.model.document import Document

from taj_core.checklist.doctype.checklist_answer.checklist_answer import create_checklist_answer_from_template
from taj_core.checklist.permissions import is_checklist_manager
from taj_core.checklist.rules import parse_weeks_of_month


class ChecklistQuestionTemplate(Document):
    def validate(self):
        validate_template(self)


def validate_template(doc):
    if not doc.template_name:
        frappe.throw(_("Template Name is required."))

    if not doc.questions:
        frappe.throw(_("At least one checklist question is required."))

    question_names = []
    for row in doc.questions:
        if not row.question:
            frappe.throw(_("Checklist question row cannot be empty."))
        question_names.append(row.question)

    if len(question_names) != len(set(question_names)):
        frappe.throw(_("Duplicate questions are not allowed in the same template."))

    if not getattr(doc, "enable_qc_review", 0) and frappe.db.exists(
        "Checklist Question", {"name": ["in", question_names], "qc_only": 1}
    ):
        frappe.throw(_("Enable optional Quality review before adding Quality-only questions."))

    # On scheduled sites, the schedule validates its own assignment.
    if (
        not frappe.db.exists("DocType", "Checklist Schedule")
        and doc.assignment_type == "Specific User"
        and not doc.assigned_user
    ):
        frappe.throw(_("Assigned User is required when Assignment Type is Specific User."))

    if doc.periodicity == "Weeks of Month":
        try:
            weeks = parse_weeks_of_month(getattr(doc, "weeks_of_month", None))
        except ValueError as exc:
            frappe.throw(_(str(exc)))
        doc.weeks_of_month = ",".join(str(week) for week in weeks)

    if frappe.utils.cint(doc.enable_time_control):
        if not doc.schedule_time:
            frappe.throw(_("Schedule Time is required when Time Control is enabled."))

        if not frappe.utils.cint(doc.completion_window_minutes):
            frappe.throw(_("Completion Window Minutes is required when Time Control is enabled."))

    if frappe.utils.cint(getattr(doc, "notify_on_overdue", 0)) and not frappe.utils.cint(doc.enable_time_control):
        frappe.throw(_("Time Control must be enabled when overdue notification is enabled."))

    escalation_minutes = frappe.utils.cint(getattr(doc, "escalate_after_minutes", 0))
    if escalation_minutes < 0:
        frappe.throw(_("Escalate After Minutes cannot be negative."))
    if escalation_minutes and not frappe.utils.cint(getattr(doc, "notify_on_overdue", 0)):
        frappe.throw(_("Overdue notification must be enabled before escalation can be configured."))
    if getattr(doc, "escalation_user", None) and not escalation_minutes:
        frappe.throw(_("Escalate After Minutes is required when an Escalation User is configured."))

    if frappe.utils.cint(getattr(doc, "required_before_production", 0)) and getattr(doc, "cycle_behavior", None) != "Fresh Every Cycle":
        frappe.throw(_("A checklist required before production must use Fresh Every Cycle behavior."))


@frappe.whitelist()
def create_checklist_answer_from_template_form(template_name=None):
    if not is_checklist_manager(frappe.session.user):
        frappe.throw(_("Only Checklist Manager can generate checklist from template."), frappe.PermissionError)

    if not template_name:
        frappe.throw(_("Template is required."))

    doc = frappe.get_doc("Checklist Question Template", template_name)
    validate_template(doc)

    if frappe.db.exists("DocType", "Checklist Schedule"):
        frappe.throw(
            _(
                "Use Checklist Schedule to create checklists. Create or open a Manual schedule for this template."
            ),
            frappe.ValidationError,
        )

    created = create_checklist_answer_from_template(template_name=doc.name)
    return {
        "name": created.name,
        "redirect_to": f"Form/Checklist Answer/{created.name}",
    }
