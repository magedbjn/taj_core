import frappe


LEGACY_PRINT_FORMATS = [
    "CC All",
    "CC Buffet Output",
    "CC Cooking",
    "CC Cooking 2",
    "CC Cooking 3",
    "CC Cooking by Pouch",
    "CC Menu Location",
    "CC Pallet",
    "CC Pallet Label 10*15",
    "CC Pallet Location",
    "Cc Pallet Plan All Group",
    "CC Palte 112,69",
    "CC WH to Buffet",
]


def execute():
    for name in LEGACY_PRINT_FORMATS:
        if not frappe.db.exists(
            "Print Format",
            name,
        ):
            continue

        doc_type = frappe.db.get_value(
            "Print Format",
            name,
            "doc_type",
        )

        if doc_type != "Catering Center":
            frappe.throw(
                f"Refusing to delete {name}: "
                f"unexpected DocType {doc_type}"
            )

        frappe.delete_doc(
            "Print Format",
            name,
            force=True,
            ignore_permissions=True,
        )

    frappe.clear_cache()
