import frappe
from frappe.utils.pdf import get_pdf
from pypdf import PdfWriter

FORMATS = {
    "Kitchen": ("Catering Production Sheet",),
    "Buffets": ("Catering Distribution Sheet",),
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
    if not plans:
        frappe.throw("No calculated production plans available.")
    writer = PdfWriter()
    for fmt in FORMATS[mode]:
        for entry in plans:
            doc = frappe.get_doc("Catering Production Plan", entry.name)
            doc.check_permission("read")
            if not frappe.has_permission(doc.doctype, "print", doc=doc):
                frappe.throw("Print permission required.", frappe.PermissionError)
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
