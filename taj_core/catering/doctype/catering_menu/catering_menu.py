import frappe

from frappe.model.document import Document
from frappe.utils import cint, getdate, today


class CateringMenu(Document):
    def validate(self):
        if not (self.catering_name or "").strip():
            frappe.throw("Catering Name is required.")
        if cint(self.qty) <= 0:
            frappe.throw("Quantity must be greater than zero.")
        if cint(self.menu_year) < 0:
            frappe.throw("Menu Year cannot be negative.")
        if not cint(self.menu_year):
            self.menu_year = getdate(
                self.posting_date or today()
            ).year

        if cint(self.version_no) < 1:
            frappe.throw(
                "Menu Version must be 1 or greater."
            )

        if (
            self.previous_menu
            and self.previous_menu == self.name
        ):
            frappe.throw(
                "Previous Menu cannot be the same Menu."
            )

        seen = {self.name} if self.name else set()
        previous = self.previous_menu
        while previous:
            if previous in seen:
                frappe.throw("Circular Previous Menu reference is not allowed.")
            seen.add(previous)
            previous = frappe.db.get_value("Catering Menu", previous, "previous_menu")

        existing = frappe.db.exists(
            "Catering Menu",
            {
                "catering_name":
                    self.catering_name,
                "menu_year":
                    cint(self.menu_year),
                "version_no":
                    cint(self.version_no),
                "name":
                    ["!=", self.name or ""],
            },
        )

        if existing:
            frappe.throw(
                "A Menu with the same name, year "
                "and version already exists: "
                f"{existing}"
            )

    def before_submit(self):
        if not self.dish_lines:
            frappe.throw("Menu requires at least one dish line.")
        from taj_core.catering.services.menu_validation import require_menu
        require_menu(self)

    @frappe.whitelist(methods=["POST"])
    def copy_for_new_version(
        self,
        menu_year=None,
        version_no=None,
        catering_name=None,
    ):
        if self.is_new():
            frappe.throw(
                "Save the Menu before copying it."
            )

        self.check_permission("read")
        new_doc = frappe.copy_doc(self)

        new_doc.name = None
        new_doc.docstatus = 0
        new_doc.amended_from = None
        new_doc.disabled = 0
        new_doc.previous_menu = self.name
        new_doc.posting_date = today()

        new_doc.menu_year = (
            cint(menu_year)
            or cint(self.menu_year)
            or getdate(today()).year
        )

        new_doc.version_no = (
            cint(version_no)
            or cint(self.version_no)
            + 1
        )

        if catering_name:
            new_doc.catering_name = (
                catering_name
            )

        new_doc.insert()

        return {
            "name": new_doc.name,
            "dish_count": len(
                new_doc.dish_lines or []
            ),
        }
