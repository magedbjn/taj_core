import frappe


def execute(filters=None):
    frappe.only_for("System Manager")
    fields = ["name", "season", "item", "dish", "uom", "decision", "current_rate", "recommended_rate", "approved_rate", "approved_by", "approved_at", "reason"]
    columns = [dict(fieldname=f, label=f.replace("_", " ").title(), fieldtype="Float" if f.endswith("_rate") else "Data", width=150) for f in fields]
    return columns, frappe.get_list("Catering Rate Decision", filters={"docstatus": 1}, fields=fields, order_by="approved_at desc", limit_page_length=0)
