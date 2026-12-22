import frappe
from frappe import _
from taj_core.catering.report.catering_surplus_analysis.catering_surplus_analysis import execute as surplus


def execute(filters=None):
    frappe.only_for("System Manager")
    filters = filters or {}
    item, uom = filters.get("item"), filters.get("uom")
    if not item or not uom:
        frappe.throw(_("Select an item and a unit of measure."))
    frappe.get_doc('Item', item).check_permission('read')
    frappe.get_doc('UOM', uom).check_permission('read')
    conditions = {"season_type": filters["season_type"]} if filters.get("season_type") else {}
    seasons = frappe.get_list("Catering Season", filters=conditions,
                              fields=["name", "start_date"], order_by="start_date asc, name asc",
                              limit_page_length=0)
    columns = [dict(fieldname="season", label=_("Season"), fieldtype="Link", options="Catering Season", width=180)]
    rows = []
    for season in seasons:
        cols, data, _message = surplus({"season": season.name})
        if len(columns) == 1:
            columns.extend(cols)
        matches = [dict(row, season=season.name) for row in data if row.get("item") == item and row.get("uom") == uom]
        rows.extend(matches or [dict(season=season.name, item=item, uom=uom, return_status="No matching records")])
    # Chart only observed planning values; never replace missing values with zero.
    observed = [row for row in rows if row.get("effective_demand_qty") is not None]
    chart = {"data": {"labels": [row["season"] for row in observed], "datasets": [
        {"name": _("Planned Required"), "values": [row["effective_demand_qty"] for row in observed]}]}, "type": "bar"} if observed else None
    return columns, rows, _("Comparison uses one item and one UOM. Missing records are not zero. Planned quantities are not actual consumption."), chart
