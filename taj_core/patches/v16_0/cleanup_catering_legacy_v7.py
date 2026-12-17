import frappe


OBSOLETE_DOCTYPES = [
    "Catering Capacity Item",
    "Catering Center Buffet Exception",
    "Catering Buffet Requirement Item",
    "Catering Buffet Requirement Buffet",
    "Catering Buffet Requirement",
    "Catering Buffet Company",
    "Catering Capacity",
]


OBSOLETE_COLUMNS = {
    "Catering Center": [
        "posting_date",
        "person_qty",
        "buffet_exception",
        "total_buffet_person_qty",
        "person_qty_difference",
    ],
    "Catering Center Buffet": [
        "buffet_company",
        "person_qty",
        "is_closed",
    ],
    "Catering Service Period": [
        "location",
    ],
}


def _drop_column(doctype, fieldname):
    if not frappe.db.table_exists(doctype):
        return

    columns = {
        row[0]
        for row in frappe.db.sql(
            f"SHOW COLUMNS FROM `tab{doctype}`"
        )
    }

    if fieldname not in columns:
        return

    frappe.db.sql_ddl(
        f"ALTER TABLE `tab{doctype}` "
        f"DROP COLUMN `{fieldname}`"
    )


def _remove_doctype(doctype):
    for print_format in frappe.get_all(
        "Print Format",
        filters={"doc_type": doctype},
        pluck="name",
    ):
        frappe.delete_doc(
            "Print Format",
            print_format,
            force=True,
            ignore_permissions=True,
        )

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

    frappe.db.delete(
        "Singles",
        {"doctype": doctype},
    )

    if frappe.db.table_exists(doctype):
        frappe.db.sql_ddl(
            f"DROP TABLE `tab{doctype}`"
        )

    if frappe.db.exists(
        "DocType",
        doctype,
    ):
        frappe.db.delete(
            "DocType",
            {"name": doctype},
        )


def execute():
    for doctype, fields in OBSOLETE_COLUMNS.items():
        for fieldname in fields:
            _drop_column(
                doctype,
                fieldname,
            )

    for doctype in OBSOLETE_DOCTYPES:
        _remove_doctype(
            doctype
        )

    frappe.clear_cache()
