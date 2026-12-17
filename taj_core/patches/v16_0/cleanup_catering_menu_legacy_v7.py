import frappe


LEGACY_MENU_PRINT_FORMATS = [
    "Catering Menu 2",
    "CC Menu Request Materials",
    "CM 'Main Dishes'",
    "CTG-CM Menu 1",
]


def execute():
    for print_format in LEGACY_MENU_PRINT_FORMATS:
        if frappe.db.exists(
            "Print Format",
            print_format,
        ):
            frappe.delete_doc(
                "Print Format",
                print_format,
                force=True,
                ignore_permissions=True,
            )

    doctype = "Catering Menu Item"

    frappe.db.delete(
        "DocField",
        {"parent": doctype},
    )

    frappe.db.delete(
        "DocPerm",
        {"parent": doctype},
    )

    frappe.db.delete(
        "Custom Field",
        {"dt": doctype},
    )

    frappe.db.delete(
        "Property Setter",
        {"doc_type": doctype},
    )

    if frappe.db.table_exists(
        doctype
    ):
        frappe.db.sql_ddl(
            "DROP TABLE "
            "`tabCatering Menu Item`"
        )

    if frappe.db.exists(
        "DocType",
        doctype,
    ):
        frappe.db.delete(
            "DocType",
            {"name": doctype},
        )

    # Drop obsolete parent column only if it still exists.
    if frappe.db.table_exists(
        "Catering Menu"
    ):
        columns = {
            row[0]
            for row in frappe.db.sql(
                "SHOW COLUMNS "
                "FROM `tabCatering Menu`"
            )
        }

        # Child table fields normally do not create
        # a parent DB column, but this keeps cleanup
        # safe across historical schema variants.
        if "items" in columns:
            frappe.db.sql_ddl(
                "ALTER TABLE `tabCatering Menu` "
                "DROP COLUMN `items`"
            )

    frappe.clear_cache()
