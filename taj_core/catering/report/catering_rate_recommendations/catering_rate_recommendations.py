import frappe
from frappe import _
from taj_core.catering.report.catering_season_summary.catering_season_summary import execute as summary


def execute(filters=None):
    frappe.only_for("System Manager")
    columns, rows, _message = summary(filters)
    columns.extend([
        dict(fieldname="recommended_rate", label=_("Recommended Rate"), fieldtype="Float", width=150),
        dict(fieldname="confidence", label=_("Confidence"), fieldtype="Data", width=110),
        dict(fieldname="reason", label=_("Blocking Reason"), fieldtype="Data", width=420),
    ])
    for row in rows:
        row["confidence"] = "Insufficient evidence"
        missing = ["verified item exposures", "actual issued quantity", "return completeness", "shortage assessment"]
        if row.get("operational_return") is None:
            missing.append("recorded operational returns")
        row["reason"] = _("Missing: {0}").format(", ".join(missing))
        row["recommended_rate"] = None
    return columns, rows, _("Readiness only: no rate is calculated or changed until verified evidence is available.")
