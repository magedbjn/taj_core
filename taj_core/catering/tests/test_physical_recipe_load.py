"""Capacity-safe recipe scheduling; no database writes or real production data."""
from types import SimpleNamespace as Record
from unittest import TestCase
from unittest.mock import Mock, patch

from taj_core.catering.services.calculation_engine import calculate_dish_doc
from taj_core.catering.doctype.catering_workstation.catering_workstation import get_dish_capacity


class TestPhysicalRecipeLoad(TestCase):
    def setUp(self):
        self.station = Record(capacity_qty=12., capacity_uom="Basket", disabled=0, check_permission=Mock())
        self.items = {
            "CHICKEN": Record(name="CHICKEN", disabled=0, stock_uom="Kg", purchase_uom="Kg",
                              uoms=[], check_permission=Mock()),
            "SAUCE": Record(name="SAUCE", disabled=0, stock_uom="Pouch", purchase_uom="Pouch",
                            uoms=[Record(uom="Kg", conversion_factor=.5),
                                  Record(uom="Basket", conversion_factor=56)], check_permission=Mock()),
        }
        db = Mock()
        db.exists.return_value = True
        db.get_value.side_effect = lambda dt, name, field: int(name in {"Pouch", "Basket", "Chafing Dish"})
        for name, value in {
            "frappe.db": db,
            "frappe.get_doc": Mock(side_effect=lambda dt, name: self.items[name] if dt == "Item" else self.station),
            "frappe.throw": Mock(side_effect=lambda message: (_ for _ in ()).throw(ValueError(message))),
        }.items():
            p = patch(name, value)
            p.start()
            self.addCleanup(p.stop)

    def dish(self, capacity=300):
        return {
            "name": "Kabsa", "dish_name": "Kabsa", "production_mode": "Batch Cook",
            "recipe_method": "Total Recipe Load", "default_workstation": "Kettle",
            "workstation_load_qty": capacity, "workstation_load_uom": "Kg",
            "output_uom": "Chafing Dish", "output_container_capacity_qty": 10,
            "output_container_capacity_uom": "Kg", "output_full_units_only": 1,
            "materials": [
                dict(material_item="CHICKEN", material_role="Main Driver", qty=.3, uom="Kg",
                     for_qty=1, for_uom="Person", issue_uom="Kg", issue_rounding="Exact"),
                dict(material_item="SAUCE", material_role="Dependent", qty=.1, uom="Pouch",
                     for_qty=1, for_uom="Person", issue_uom="Basket", issue_rounding="Exact"),
            ],
        }

    def test_full_cycle_and_basket_remainder(self):
        r = calculate_dish_doc(self.dish(), 600)
        self.assertEqual(r["persons_per_run"], 600)
        self.assertEqual(r["runs"], 1)
        self.assertEqual(r["cycle_loads"], [300])
        self.assertEqual(r["output_qty"], 30)
        self.assertEqual(r["output_per_full_run"], 30)
        chicken, sauce = r["rows"]
        self.assertEqual(chicken["production_qty"], 180)
        self.assertEqual(sauce["production_qty"], 60)
        self.assertEqual(sauce["issue_display"], "1 Basket + 4 Pouch")
        self.assertEqual(sauce["batch_display"], "1 Basket + 4 Pouch")
        self.assertEqual(sauce["issue_qty"], 60)
        self.assertEqual(sauce["issue_uom"], "Pouch")

    def test_partial_last_cycle_uses_whole_pouches(self):
        r = calculate_dish_doc(self.dish(), 601)
        self.assertEqual(r["cycle_persons"], [600, 1])
        self.assertEqual(r["cycle_materials"][1]["quantities"], [60, 1])
        self.assertEqual(r["rows"][1]["production_qty"], 61)
        self.assertEqual(r["rows"][1]["purchase_qty"], 61)
        self.assertTrue(all(load <= 300 for load in r["cycle_loads"]))
        self.assertIn("Last run: 1 Pouch", r["rows"][1]["note"])

    def test_rounding_before_capacity(self):
        r = calculate_dish_doc(self.dish(5.6), 11)
        self.assertEqual(r["persons_per_run"], 10)
        self.assertEqual(r["runs"], 2)
        self.assertEqual(r["cycle_materials"][1]["quantities"], [1, 1])
        self.assertTrue(all(load <= 5.6 for load in r["cycle_loads"]))

    def test_missing_weight_blocks(self):
        self.items["SAUCE"].uoms.pop(0)
        with self.assertRaisesRegex(ValueError, "verified load conversion"):
            calculate_dish_doc(self.dish(), 600)

    def test_explicit_weight_and_zero_demand(self):
        self.items["SAUCE"].uoms.pop(0)
        d = self.dish()
        d["materials"][1].update(recipe_load_conversion_factor=2, recipe_load_conversion_uom="Kg")
        r = calculate_dish_doc(d, 0)
        self.assertEqual((r["runs"], r["output_qty"], r["persons_per_run"]), (0, 0, 600))

    def test_station_fallback_and_override(self):
        self.assertEqual(get_dish_capacity({"default_workstation": "Kettle"}), (12, "Basket"))
        self.assertEqual(get_dish_capacity(self.dish()), (300, "Kg"))
        self.station.disabled = 1
        with self.assertRaisesRegex(ValueError, "disabled"):
            get_dish_capacity(self.dish())

    def test_too_small_for_one_person(self):
        with self.assertRaisesRegex(ValueError, "One person's recipe"):
            calculate_dish_doc(self.dish(1), 1)

    def test_heat_capacity_in_pouches_not_baskets(self):
        dish = dict(name="Heat", dish_name="Heat", production_mode="Heat / Reheat",
                    default_workstation="Kettle", workstation_load_qty=60,
                    workstation_load_uom="Pouch", item_code="SAUCE",
                    serving_qty=1, serving_uom="Pouch", serving_for_qty=1,
                    serving_for_uom="Person", handling_uom="Basket", handling_content_qty=56,
                    handling_content_uom="Pouch", input_qtyuom_same_as_output=1,
                    issue_uom="Basket", issue_rounding="Exact", purchase_rounding="Exact")
        r = calculate_dish_doc(dish, 61)
        self.assertEqual(r["runs"], 2)
        self.assertEqual(r["cycle_loads"], [60, 1])
        self.assertEqual(r["rows"][0]["production_qty"], 61)
        self.assertEqual(r["rows"][0]["batch_display"], "1 Basket + 4 Pouch")
