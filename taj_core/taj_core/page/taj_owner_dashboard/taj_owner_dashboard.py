"""Read-only view of Taj's visible orders, output and active plans."""
import frappe
from frappe import _
from frappe.utils import getdate

from .metrics import period, summarize

COMPANY = "Taj Food Factory for Ready Meals"
ROLE = "Taj Owner Dashboard"


def _visible(doctype, fields, filters):
    return frappe.get_list(
        doctype, fields=fields, filters=filters, order_by="name asc", limit_page_length=0
    )


def _lines(doctype, parent, field, parents, fields, **filters):
    if not parents:
        return []
    # Child tables inherit access from the permission-filtered parent names above.
    return frappe.get_all(
        doctype,
        filters=dict(parenttype=parent, parentfield=field, parent=["in", parents], **filters),
        fields=["parent", "item_code", "stock_uom", *fields],
        order_by="parent asc, idx asc",
        limit_page_length=0,
    )


@frappe.whitelist(methods=["GET"])
def overview(preset="3", start=None, end=None):
    if frappe.session.user != "Administrator" and ROLE not in frappe.get_roles():
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    for dt in ("Company", "Item", "Sales Order", "Stock Entry", "Production Plan", "Work Order"):
        if not frappe.has_permission(dt, "read"):
            frappe.throw(_("Read permission required for {0}").format(_(dt)), frappe.PermissionError)
    frappe.get_doc("Company", COMPANY).check_permission("read")
    today = getdate()
    try:
        first, last = period(today, preset, start, end)
    except (TypeError, ValueError):
        frappe.throw(_("Choose a valid period ending by today (up to 731 days)."))

    base = dict(company=COMPANY, docstatus=1)
    fields = ["name", "transaction_date", "status", "per_delivered", "skip_delivery_note"]
    orders = {}
    for f in (dict(transaction_date=["between", [first, last]]),
              dict(status=["not in", ["Completed", "Closed", "Cancelled", "To Bill"]])):
        for order in _visible("Sales Order", fields, {**base, **f}):
            order.transaction_date = getdate(order.transaction_date)
            orders[order.name] = order

    lines = _lines("Sales Order Item", "Sales Order", "items", list(orders),
                   ["stock_qty", "delivered_qty", "conversion_factor"])
    entries = _visible("Stock Entry", ["name"], dict(
        **base, purpose="Manufacture", posting_date=["between", [first, last]]
    ))
    outputs = _lines("Stock Entry Detail", "Stock Entry", "items", [e.name for e in entries],
                     ["transfer_qty"], is_finished_item=1)
    plans = _visible("Production Plan", ["name"], dict(
        **base, status=["not in", ["Closed", "Completed", "Cancelled"]]
    ))
    ids = [p.name for p in plans]
    rows = _lines("Production Plan Item", "Production Plan", "po_items", ids,
                  ["name", "planned_start_date", "planned_qty", "produced_qty"])
    jobs = _visible("Work Order", [
        "production_plan", "production_plan_item", "production_item", "qty", "status", "planned_end_date"
    ], dict(**base, production_plan=["in", ids])) if ids else []
    codes = {row.item_code for group in (lines, outputs, rows) for row in group if row.item_code}
    item_fields = ["name", "item_name", "item_group"]
    if frappe.get_meta("Item").has_field("item_name_arabic") and frappe.local.lang == "ar":
        item_fields.append("item_name_arabic")
    items = {i.name: i for i in _visible("Item", item_fields, {"name": ["in", sorted(codes)]})} if codes else {}
    if set(items) != codes or any(not row.item_code for group in (lines, outputs, rows) for row in group):
        frappe.throw(_("Cannot verify all items. Check item access and missing codes."), frappe.PermissionError)
    return summarize(items, orders.values(), lines, outputs, plans, rows, jobs, first, last, today)
