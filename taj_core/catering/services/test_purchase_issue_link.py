"""Run with bench --site test1.com run-tests --module taj_core.catering.services.test_purchase_issue_link."""
from types import SimpleNamespace as Record
from unittest import TestCase
from unittest.mock import Mock, patch

from taj_core.catering.services import calculation_engine as engine
from taj_core.catering.services.consolidated_purchase import capture_purchase_rule
from taj_core.catering.doctype.catering_dish.catering_dish import CateringDish


class Dish(Record):
    def as_dict(self):
        return vars(self).copy()


class TestPurchaseIssueLink(TestCase):
    def setUp(self):
        self.item = Record(name="Water", disabled=0, stock_uom="Piece", purchase_uom="Carton",
                           check_permission=Mock(), uoms=[Record(uom="Carton", conversion_factor=40),
                                                         Record(uom="Tray", conversion_factor=10)])
        self.d = Dish(check_permission=Mock(), production_mode="No Kitchen", item_code="Water", serving_qty=1, serving_uom="Piece",
                      issue_uom="Tray", issue_rounding="Exact", purchase_rounding="Round Up",
                      purchase_required=1, issue_required=1, use_purchase_uom_for_issue=1)
        self.docs = self.start_patch("frappe.get_doc", return_value=self.item)
        self.db = self.start_patch("frappe.db")
        self.db.get_value.return_value = 0
        self.start_patch("taj_core.catering.doctype.catering_workstation.catering_workstation.get_capacity",
                         return_value=(100, "Piece"))

    def start_patch(self, name, **kwargs):
        manager = patch(name, **kwargs)
        self.addCleanup(manager.stop)
        return manager.start()

    def row(self):
        return engine.calculate_dish_doc(self.d, 1050)["rows"][0]

    def test_preview_plan_and_purchase_snapshot(self):
        self.start_patch("taj_core.catering.services.menu_validation.require_menu")
        self.docs.side_effect = lambda dt, name: {
            "Item": self.item, "Catering Dish": self.d,
            "Catering Menu": {"dish_lines": [Record(dish="Water")]},
        }[dt]
        row = CateringDish.preview_calculation(self.d, 1050)["rows"][0]
        self.assertEqual(row, engine.calculate_menu_plan("Test", 1050)["rows"][0])
        for side in ("purchase", "issue", "receiving"):
            self.assertEqual((row[side + "_qty"], row[side + "_uom"]), (27, "Carton"))
        self.assertEqual(capture_purchase_rule(row)["pack_qty"], 40)

    def test_toggle_and_old_record(self):
        del self.d.use_purchase_uom_for_issue
        old = self.row()
        self.assertEqual((old["issue_uom"], old["issue_qty"]), ("Tray", 105))
        self.d.use_purchase_uom_for_issue = 1
        CateringDish._validate_packaging(self.d)
        self.assertEqual(self.row()["issue_qty"], 27)
        self.d.use_purchase_uom_for_issue = 0
        CateringDish._validate_packaging(self.d)
        self.assertEqual(self.row(), old)

    def test_item_changes(self):
        self.item.uoms[0].conversion_factor = 24
        self.assertEqual(self.row()["issue_qty"], 44)
        self.item.purchase_uom = "Tray"
        self.assertEqual(self.row()["issue_qty"], 105)
        self.item.purchase_uom = None
        self.assertEqual(self.row()["issue_uom"], "Piece")
        self.item.purchase_uom = "Unknown"
        with self.assertRaisesRegex(ValueError, "Missing UOM"):
            self.row()

    def test_rounding(self):
        for method, qty in (("Exact", 26.25), ("Round Up", 27), ("Round Down", 26),
                            ("Nearest Whole", 26), ("Half Round", 26.5)):
            with self.subTest(method=method):
                self.d.purchase_rounding = method
                row = self.row()
                self.assertEqual((row["issue_qty"], row["purchase_qty"]), (qty, qty))
                self.assertEqual(row["issue_rule"], row["purchase_rule"])
        self.db.get_value.return_value = 1
        self.assertEqual(self.row()["issue_qty"], 27)

    def test_disabled_sides(self):
        for buy, issue in ((0, 1), (1, 0), (0, 0)):
            self.d.purchase_required, self.d.issue_required = buy, issue
            row = self.row()
            self.assertEqual((row["purchase_qty"], row["issue_qty"]), (27 * buy, 105 * issue))

    def test_kitchen(self):
        for mode in ("Heat / Reheat", "Cook / Steam", "Preparation Only"):
            self.d.production_mode = mode
            self.d.handling_uom = self.d.output_uom = "Piece"
            self.d.input_qtyuom_same_as_output = 1
            self.d.issue_uom, self.d.issue_rounding = "Piece", "Round Up"
            self.d.serving_qty = 1.001
            self.d.use_purchase_uom_for_issue = 0
            old = self.row()
            self.d.use_purchase_uom_for_issue = 1
            row = self.row()
            for key in ("production_qty", "runs", "output_qty", "purchase_qty"):
                self.assertEqual(row[key], old[key])
            self.assertEqual(row["issue_qty"], row["purchase_qty"])

    def test_recipe_methods(self):
        mat = dict(material_item="Water", material_role="Main Driver", qty=1, uom="Piece",
                   full_batch_qty=25, full_batch_uom="Piece", qty_per_output=5,
                   include_in_purchase=1, include_in_warehouse_issue=1, purchase_rounding="Round Up",
                   issue_uom="Tray", issue_rounding="Exact")
        self.d.production_mode, self.d.materials, self.d.output_uom = "Batch Cook", [mat], "Piece"
        for method in engine.RECIPE_METHODS:
            with self.subTest(method=method):
                self.d.recipe_method = method
                mat["use_purchase_uom_for_issue"] = 0
                old = self.row()
                mat["use_purchase_uom_for_issue"] = 1
                row = self.row()
                self.assertEqual((row["issue_uom"], row["issue_qty"]), ("Carton", 27))
                for key in ("production_qty", "runs", "output_qty", "purchase_qty"):
                    self.assertEqual(row[key], old[key])
                self.assertEqual(mat["issue_uom"], "Tray")

    def menu_fixture(self):
        class Menu(dict):
            check_permission = Mock()

        self.start_patch("taj_core.catering.services.menu_validation.require_menu")
        self.item.is_purchase_item = 1
        self.item.uoms[0].conversion_factor = 24
        dates = Dish(**vars(self.d))
        dates.item_code = "Dates"
        self.d.name = "Water"
        dates.name = "Dates"
        lines = [Record(name=str(i), dish=dish, service_period=day, meal_type=meal, serving_qty=qty,
                        service_location=None, serving_for_qty=1)
                 for i, (day, meal, dish, qty) in enumerate([
                     ("Day 8", "Breakfast", "Water", 0), ("Day 9", "Breakfast", "Water", 4),
                     ("Day 9", "Breakfast", "Dates", 1), ("Day 9", "Dinner", "Water", 0)])]
        menu = Menu(dish_lines=lines)
        self.docs.side_effect = lambda dt, name: {
            "Item": self.item, "Catering Dish": dates if name == "Dates" else self.d,
            "Catering Menu": menu,
        }[dt]
        return lines

    def test_day_and_meal_portion(self):
        self.menu_fixture()
        for day, meal, expected in [("Day 8", "Breakfast", 600), ("Day 9", "Breakfast", 2400),
                                    ("Day 9", "Dinner", 600)]:
            rows = engine.calculate_menu_plan("M", 600, day, meal)["rows"]
            self.assertEqual(rows[0]["base_demand_qty"], expected)
            self.assertEqual(rows[0]["issue_qty"], expected / 24)
            self.assertEqual(rows[0]["purchase_qty"], expected / 24)
            if expected == 2400:
                self.assertEqual(rows[1]["base_demand_qty"], 600)
        self.assertEqual(self.d.serving_qty, 1)

    def test_location_portion(self):
        lines = self.menu_fixture()
        lines[1].service_location = "A"
        for location, expected in (("A", ["Water", "Dates"]), ("B", ["Dates"])):
            rows = engine.calculate_menu_plan("M", 300, "Day 9", "Breakfast", service_location=location)["rows"]
            self.assertEqual([row["item_code"] for row in rows], expected)

    def test_adjustment_on_custom_portion(self):
        from taj_core.catering.doctype.catering_production_plan.catering_production_plan import CateringProductionPlan
        self.menu_fixture()
        plan = Record(catering_menu="M", service_period="Day 9", meal_type="Breakfast",
                      _primary_demand_row=CateringProductionPlan._primary_demand_row)
        qty, uom = CateringProductionPlan._dish_scope_base_demand(plan, "Water", {"A": 300, "B": 300})
        self.assertEqual((qty, uom), (2400, "Piece"))
        for kind, change, expected in (("Add Qty", 24, 2424), ("Override", 1200, 1200), ("Percentage", 10, 2640)):
            factor = CateringProductionPlan._adjustment_factor(qty, kind, change)
            rows = engine.calculate_menu_plan("M", 600, "Day 9", "Breakfast", {"Water": factor})["rows"]
            self.assertAlmostEqual(rows[0]["base_demand_qty"], expected)
            self.assertEqual(rows[1]["base_demand_qty"], 600)

    def test_menu_purchase_preview(self):
        from decimal import Decimal
        from taj_core.catering.services.purchase_requirements import preview
        self.menu_fixture()
        contexts = [dict(menu="M", period="Day 9", meal="Breakfast", persons=301, location=loc)
                    for loc in ("A", "B")]
        result = preview(contexts)
        self.assertEqual(result["blockers"], [])
        water = next(r for r in result["rows"] if r["item_code"] == "Water")
        self.assertEqual(Decimal(water["required_stock_qty"]), 2408)
        self.assertEqual(Decimal(water["purchase_qty"]), 101)

    def test_shared_meal_package(self):
        from decimal import Decimal
        from taj_core.catering.services.purchase_requirements import preview
        lines = self.menu_fixture()
        lines[1].dish = None
        lines[1].meal_package = "Water pack"
        package = Mock()
        package.get.return_value = [Record(dish="Water", serving_qty=3, serving_for_qty=1)]
        get_doc = self.docs.side_effect
        self.docs.side_effect = lambda dt, name: package if dt == "Catering Meal Package" else get_doc(dt, name)
        result = preview([dict(menu="M", period="Day 9", meal="Breakfast", persons=100)])
        self.assertEqual(result["blockers"], [])
        water = next(r for r in result["rows"] if r["item_code"] == "Water")
        self.assertEqual(Decimal(water["required_stock_qty"]), 300)
        self.assertEqual(Decimal(water["purchase_qty"]), 13)

    def test_fractional_serving_and_reset(self):
        from decimal import Decimal
        from taj_core.catering.services.purchase_requirements import preview
        lines = self.menu_fixture()
        self.item.stock_uom = self.d.serving_uom = self.d.issue_uom = "Kg"
        self.item.purchase_uom = "Kg"
        self.d.serving_qty = 0.5
        self.d.purchase_rounding = "Exact"
        for value, expected in ((None, 300), (0.75, 450), (1, 600), (0, 300)):
            with self.subTest(serving=value):
                lines[0].serving_qty = value
                row = engine.calculate_menu_plan("M", 600, "Day 8", "Breakfast")["rows"][0]
                for key in ("base_demand_qty", "purchase_qty", "issue_qty"):
                    self.assertEqual(row[key], expected)
                result = preview([dict(menu="M", period="Day 8", meal="Breakfast", persons=600)])
                self.assertEqual(result["blockers"], [])
                self.assertEqual(Decimal(result["rows"][0]["purchase_qty"]), expected)
                self.assertEqual(self.d.serving_qty, 0.5)
