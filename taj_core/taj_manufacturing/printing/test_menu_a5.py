
from datetime import date
from unittest import TestCase, mock

import frappe
from . import menu_a5 as menu


def row(**kwargs):
    return frappe._dict(kwargs)


class TestMenuA5(TestCase):

    def setUp(self):
        patcher = mock.patch.object(menu, "fail", side_effect=ValueError)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.item = row(
            name="A",
            stock_uom="Piece",
            item_group="Ready To Eat",
            has_expiry_date=1,
            weight_per_unit=0.2,
            weight_uom="Kg"
        )

    def test_normalize_bom(self):
        rows = [
            row(item_code="A", operation="Breakfast", stock_qty=200)
        ]
        result = menu.normalize_rows(
            rows, 100, "stock_qty", lambda _: self.item
        )
        self.assertEqual(result[0].qty, 2)

    def test_unknown_operation(self):
        with self.assertRaises(ValueError):
            menu.normalize_rows(
                [row(item_code="A", operation="Cooking", stock_qty=2)],
                1, "stock_qty", lambda _: self.item
            )

    def test_weight_conversion(self):
        self.assertEqual(menu.weight_grams(self.item), 200)
        self.item.weight_uom = None
        self.assertIsNone(menu.weight_grams(self.item))

    def test_earliest_expiry(self):
        planned = [row(item_code="A", qty=2, item=self.item)]

        dates = {
            "B1": row(item="A", expiry_date="2028-04-17"),
            "B2": row(item="A", expiry_date="2028-04-15")
        }

        with mock.patch.object(
            menu, "getdate", side_effect=date.fromisoformat
        ):
            expiry, missing = menu.expiry_evidence(
                planned,
                [{"A": {"B1": 100, "B2": 100}}],
                dates.__getitem__,
                100
            )

        self.assertEqual(expiry, "2028-04-15")
        self.assertEqual(missing, [])

    def test_missing_expiry_coverage(self):
        planned = [row(item_code="A", qty=1, item=self.item)]

        expiry, missing = menu.expiry_evidence(
            planned,
            [{"A": {"B1": 100}}],
            lambda _: row(item="A", expiry_date=None),
            100
        )

        self.assertIsNone(expiry)
        self.assertEqual(missing, ["A"])

    def test_bundle_precedence(self):
        detail = row(
            item_code="A",
            batch_no="OLD",
            serial_and_batch_bundle="SABB"
        )

        bundle = row(
            item_code="A",
            docstatus=1,
            entries=[row(batch_no="NEW", qty=-5)]
        )

        self.assertEqual(
            menu.batch_lines(detail, lambda _: bundle, 5),
            [("NEW", 5)]
        )

    def test_expiry_edit(self):
        with mock.patch.object(
            menu, "getdate", return_value=date(2026, 12, 17)
        ):
            self.assertEqual(
                menu.validate_expiry("2028-04-16", "2028-04-17"),
                "16-04-2028"
            )

            for value in ("2028-04-18", "bad", None):
                with self.assertRaises(ValueError):
                    menu.validate_expiry(value, "2028-04-17")

    def test_optional_expiry_context(self):
        doc = row(doctype="BOM", name="BOM-TEST")

        for supplied, expected in (
            ("", ""),
            (None, ""),
            ("2028-04-16", "16-04-2028"),
        ):
            data = row(
                needs_manufacture=False,
                expiry="2028-04-17"
            )

            with mock.patch.object(menu, "source", return_value=doc), \
                 mock.patch.object(menu, "get_data", return_value=data), \
                 mock.patch.object(menu, "getdate", return_value=date(2026, 12, 17)), \
                 mock.patch.object(
                     menu,
                     "frappe",
                     mock.Mock(form_dict={"taj_menu_expiry": supplied})
                 ):
                result = menu.get_menu_a5_context(doc)
                self.assertEqual(result.expiry_text, expected)

    def test_full_substitution(self):
        planned = [
            row(item_code="A", qty=2, item=self.item, operation="breakfast")
        ]

        entry = row(
            fg_completed_qty=10,
            items=[row(
                item_code="B", original_item="A",
                transfer_qty=20, s_warehouse="WIP"
            )]
        )

        result = menu.actual_composition(
            planned, entry, lambda _: self.item
        )

        self.assertEqual(result[0].item_code, "B")

    def test_mixed_substitution(self):
        planned = [row(item_code="A", qty=2, item=self.item)]

        entry = row(
            fg_completed_qty=10,
            items=[
                row(
                    item_code="B", original_item="A",
                    transfer_qty=10, s_warehouse="WIP"
                ),
                row(
                    item_code="A",
                    transfer_qty=10, s_warehouse="WIP"
                )
            ]
        )

        with self.assertRaises(ValueError):
            menu.actual_composition(planned, entry, lambda _: self.item)


def audit(bom=None, work_order=None):
    if frappe.local.site != "test1.com":
        raise RuntimeError("Audit is restricted to test1.com")

    from frappe.utils import add_days, nowdate
    from frappe.www.printview import get_rendered_template

    print("SITE:", frappe.local.site)

    for doctype, format_name in menu.FORMATS.items():
        pf = frappe.get_doc("Print Format", format_name)
        assert pf.doc_type == doctype and not pf.disabled
        print("FORMAT PASS:", pf.name)

    if not bom:
        bom = frappe.db.get_value(
            "BOM",
            {"name": ["like", "BOM-RP-%"], "docstatus": 1},
            "name"
        )

    if not work_order:
        work_order = frappe.db.get_value(
            "Work Order",
            {"bom_no": ["like", "BOM-RP-%"], "docstatus": 1},
            "name"
        )

    previous = getattr(frappe.local, "form_dict", None)

    try:
        for dt, name in (
            ("BOM", bom),
            ("Work Order", work_order)
        ):
            if not name:
                print("SKIP:", dt, "No matching document")
                continue

            try:
                frappe.local.form_dict = frappe._dict()

                doc = menu.source(dt, name)
                data = menu.get_data(doc)

                if data.needs_manufacture:
                    selected = data.options[0]["name"]
                    data = menu.get_data(doc, selected)
                    frappe.local.form_dict.taj_menu_manufacture = selected

                print(
                    "CONTEXT:", dt, name, data.mode,
                    "ROWS:", len(data.rows),
                    "EXPIRY:", data.expiry,
                    "MODE:", data.mode
                )

                frappe.local.form_dict.taj_menu_expiry = (
                    data.expiry or add_days(nowdate(), 30)
                )

                pf = frappe.get_doc("Print Format", menu.FORMATS[dt])

                html = get_rendered_template(
                    doc, print_format=pf
                )

                assert "menu-table" in html
                assert "grand-total" in html
                assert "PREVIEW ONLY" not in html

                print("RENDER PASS:", dt)

            except Exception as exc:
                print("REVIEW:", dt, name, type(exc).__name__, str(exc))

    finally:
        frappe.local.form_dict = previous


import unittest


class TestMenuA5PrintPermissions(unittest.TestCase):

    def test_source_permissions_required(self):
        from unittest.mock import Mock, patch
        import frappe
        from taj_core.taj_manufacturing.printing import menu_a5

        for denied in ("read", "print"):
            with self.subTest(denied=denied):
                doc = Mock(docstatus=1)

                def check_permission(permission):
                    if permission == denied:
                        raise frappe.PermissionError

                doc.check_permission.side_effect = check_permission

                with patch.object(
                    frappe, "get_doc", return_value=doc
                ), patch.object(menu_a5, "validate_print") as validate:
                    with self.assertRaises(frappe.PermissionError):
                        menu_a5.source("Work Order", "WO-TEST")

                    validate.assert_not_called()

    def test_linked_evidence_is_scoped(self):
        from unittest.mock import patch
        import frappe
        from taj_core.taj_manufacturing.printing import menu_a5

        wo = frappe._dict(
            doctype="Work Order", name="WO-TEST"
        )

        entry = frappe._dict(
            name="STE-TEST",
            work_order="WO-TEST",
            docstatus=1
        )

        with patch.object(
            frappe, "get_all", return_value=["STE-TEST"]
        ) as query, patch.object(
            frappe, "get_doc", return_value=entry
        ):
            result = menu_a5._linked_work_order_docs(
                wo, "Stock Entry"
            )

            self.assertEqual(result, [entry])

            query.assert_called_once_with(
                "Stock Entry",
                filters={
                    "docstatus": 1,
                    "work_order": "WO-TEST"
                },
                pluck="name"
            )

    def test_unrelated_evidence_is_rejected(self):
        from unittest.mock import patch
        import frappe
        from taj_core.taj_manufacturing.printing import menu_a5

        wo = frappe._dict(
            doctype="Work Order", name="WO-TEST"
        )

        entry = frappe._dict(
            name="STE-OTHER",
            work_order="WO-OTHER",
            docstatus=1
        )

        with patch.object(
            frappe, "get_all", return_value=["STE-OTHER"]
        ), patch.object(
            frappe, "get_doc", return_value=entry
        ), patch.object(
            menu_a5, "fail",
            side_effect=frappe.ValidationError
        ):
            with self.assertRaises(frappe.ValidationError):
                menu_a5._linked_work_order_docs(
                    wo, "Stock Entry"
                )
