import re

import frappe
from frappe.utils.pdf import get_pdf
from pypdf import PdfWriter

FORMATS = {
    "Kitchen": ("Catering Production Sheet",),
    "Sites": ("Catering Distribution Sheet",),
    "Warehouse": ("Catering Warehouse Issue Sheet",),
    "Manager": ("Catering Beneficiary Distribution", "Catering Distribution Sheet"),
    "All": ("Catering Production Sheet", "Catering Distribution Sheet",
            "Catering Warehouse Issue Sheet", "Catering Beneficiary Distribution"),
}


@frappe.whitelist()
def download(center, mode="All"):
    frappe.get_doc("Catering Center", center).check_permission("read")
    if mode not in FORMATS:
        frappe.throw("Invalid print mode.")
    plans = frappe.get_list(
        "Catering Production Plan",
        filters={"center": center, "docstatus": ["!=", 2],
                 "calculation_status": ["in", ["Calculated", "Reviewed"]]},
        fields=["name"], order_by="service_period asc, meal_type asc, name asc",
        limit_page_length=0,
    )
    expected_count = frappe.db.count("Catering Production Plan", filters={"center": center, "docstatus": ["!=", 2], "calculation_status": ["in", ["Calculated", "Reviewed"]]})
    if len(plans) != expected_count:
        frappe.throw("Complete center printing requires access to all eligible production plans.", frappe.PermissionError)
    if not plans:
        frappe.throw("No calculated production plans available.")
    documents = []
    for entry in plans:
        doc = frappe.get_doc("Catering Production Plan", entry.name)
        doc.check_permission("read")
        if not frappe.has_permission(doc.doctype, "print", doc=doc):
            frappe.throw("Print permission required.", frappe.PermissionError)
        documents.append(doc)
    # Master ordering takes precedence; natural ordering handles Day 2 / Day 10.
    def natural(value):
        return tuple((0, int(part)) if part.isdigit() else (1, part.casefold())
                     for part in re.split(r"(\d+)", value or ""))

    def master_order(doctype, name):
        if not name:
            return (1, 0, natural(""))
        value = frappe.db.get_value(doctype, name, "sort_order") or 0
        return (0 if value > 0 else 1, value, natural(name))

    documents.sort(key=lambda doc: (
        master_order("Catering Service Period", doc.service_period),
        master_order("Catering Meal Type", doc.meal_type),
        natural(doc.name),
    ))
    writer = PdfWriter()
    if mode == "All":
        menus = list(dict.fromkeys(doc.catering_menu for doc in documents if doc.catering_menu))
        for name in menus:
            menu = frappe.get_doc("Catering Menu", name)
            menu.check_permission("read")
            if not frappe.has_permission(menu.doctype, "print", doc=menu):
                frappe.throw("Menu print permission required.", frappe.PermissionError)
            html = frappe.get_print(menu.doctype, menu.name, print_format="Catering Menu Sheet", doc=menu)
            get_pdf(html, output=writer)
    def delivery_row(row):
        return row.material_role != "Dependent" and (row.output_qty or (not row.production_qty and row.issue_qty))

    for fmt in FORMATS[mode]:
        if fmt == "Catering Distribution Sheet":
            locations = sorted({row.location or "" for doc in documents
                                for row in doc.items if delivery_row(row)})
            for location in locations:
                for doc in documents:
                    rows = [row for row in doc.items if (row.location or "") == location]
                    if not any(delivery_row(row) for row in rows):
                        continue
                    # Detached print document; never save the filtered rows.
                    view = frappe.get_doc(doc.as_dict())
                    view.set("items", [row.as_dict() for row in rows])
                    html = frappe.get_print(doc.doctype, doc.name, print_format=fmt, doc=view)
                    get_pdf(html, output=writer)
        else:
            for doc in documents:
                html = frappe.get_print(doc.doctype, doc.name, print_format=fmt, doc=doc)
                get_pdf(html, output=writer)
    frappe.local.response.filename = f"{center}-{mode}.pdf"
    frappe.local.response.filecontent = writer.write_to_bytes() if hasattr(writer, "write_to_bytes") else _bytes(writer)
    frappe.local.response.type = "pdf"


def _bytes(writer):
    from io import BytesIO
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()
