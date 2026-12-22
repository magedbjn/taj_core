"""Read-only audit before retiring legacy Catering schema."""
import frappe

CANDIDATES = (
    "Catering Menu Status",
    "Catering Menu Entry",
    "Catering Menu Entry Item",
    "Catering Menu Accessory",
    "Catering Menu Accessory Item",
)


def execute():
    """Run via bench execute; never delete records or change schema."""
    frappe.only_for("System Manager")
    result = {}
    for name in CANDIDATES:
        exists = bool(frappe.db.exists("DocType", name))
        references = []
        for source in ("DocField", "Custom Field"):
            parent_field = "parent" if source == "DocField" else "dt"
            for row in frappe.get_all(
                source,
                filters={"options": name, "fieldtype": ["in", ["Link", "Table", "Table MultiSelect"]]},
                fields=[parent_field, "fieldname", "fieldtype"],
            ):
                references.append({
                    "doctype": row.get(parent_field),
                    "fieldname": row.fieldname,
                    "fieldtype": row.fieldtype,
                    "source": source,
                })
        count = frappe.db.count(name) if exists and frappe.db.table_exists(name) else None
        result[name] = {
            "exists": exists,
            "records": count,
            "schema_references": references,
            "requires_source_review": True,
            "requires_dynamic_link_review": True,
            "safe_to_delete": False,
        }
    return result
