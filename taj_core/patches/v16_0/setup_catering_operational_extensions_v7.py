import frappe

from frappe.utils import cint, getdate, today


def execute():
    # Existing menu history gets a stable year/version.
    menus = frappe.get_all(
        "Catering Menu",
        fields=[
            "name",
            "posting_date",
            "menu_year",
            "version_no",
        ],
    )

    for row in menus:
        updates = {}

        if not cint(
            row.menu_year
        ):
            updates["menu_year"] = (
                getdate(
                    row.posting_date
                    or today()
                ).year
            )

        if cint(
            row.version_no
        ) < 1:
            updates[
                "version_no"
            ] = 1

        if updates:
            frappe.db.set_value(
                "Catering Menu",
                row.name,
                updates,
                update_modified=False,
            )

    # Convert existing served names into Catering-owned master data.
    if frappe.db.table_exists(
        "Catering Center Client"
    ):
        names = frappe.db.sql(
            """
            select distinct client
            from `tabCatering Center Client`
            where ifnull(client, '') != ''
            """,
            pluck=True,
        )

        for name in names:
            if frappe.db.exists(
                "Catering Client",
                name,
            ):
                continue

            doc = frappe.new_doc(
                "Catering Client"
            )

            doc.client_name = name
            doc.insert(
                ignore_permissions=True
            )

    # Backfill existing single-plan active Material Requests.
    plans = frappe.get_all(
        "Catering Production Plan",
        filters={
            "material_request":
                ["is", "not set"]
        },
        pluck="name",
    )

    for plan_name in plans:
        mr = frappe.db.get_value(
            "Material Request",
            {
                "title":
                    "Catering Purchase | "
                    + plan_name,
                "material_request_type":
                    "Purchase",
                "docstatus":
                    ["<", 2],
            },
            "name",
        )

        if mr:
            frappe.db.set_value(
                "Catering Production Plan",
                plan_name,
                "material_request",
                mr,
                update_modified=False,
            )

    frappe.clear_cache()
