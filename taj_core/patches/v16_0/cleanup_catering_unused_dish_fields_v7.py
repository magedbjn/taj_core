import frappe


FIELDS = [
    "output_for_qty",
    "output_for_uom",
    "align_driver_to_rounded_output",
    "default_buffet_qty",
    "operations",
]


def execute():
    doctype = "Catering Dish"

    if not frappe.db.table_exists(
        doctype
    ):
        return

    columns = {
        row[0]
        for row in frappe.db.sql(
            "SHOW COLUMNS "
            "FROM `tabCatering Dish`"
        )
    }

    for fieldname in FIELDS:
        if fieldname not in columns:
            continue

        frappe.db.sql_ddl(
            "ALTER TABLE `tabCatering Dish` "
            f"DROP COLUMN `{fieldname}`"
        )

    frappe.clear_cache()
