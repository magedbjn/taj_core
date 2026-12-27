from types import SimpleNamespace as Record
from unittest import TestCase
from unittest.mock import Mock, patch

from taj_core.catering.doctype.catering_workstation.catering_workstation import CateringWorkstation, get_capacity
from taj_core.catering.services.link_audit import definitions, inspect_schema
from taj_core.patches.v16_0.link_catering_workstations import execute


class TestCateringLinks(TestCase):
    def setUp(self):
        self.db = self.mock("frappe.db")
        self.db.exists.return_value = True
        self.db.get_value.return_value = 0
        self.station = Record(workstation="Kettle", capacity_qty=100.0, capacity_uom="Kg",
                              disabled=0, check_permission=Mock(), get_doc_before_save=lambda: None)
        self.mock("frappe.get_doc", return_value=self.station)
        def reject(message):
            raise ValueError(message)

        self.mock("frappe.throw", side_effect=reject)

    def mock(self, name, **kwargs):
        manager = patch(name, create=True, **kwargs)
        self.addCleanup(manager.stop)
        return manager.start()

    def test_schema(self):
        docs = definitions()
        self.assertGreaterEqual(len(docs), 51)
        self.assertEqual(inspect_schema(docs)["errors"], [])
        self.assertEqual(sum(f.get("options") == "Catering Workstation"
                             for d in docs.values() for f in d["fields"]), 7)

    def test_capacity(self):
        self.assertEqual(get_capacity("Kettle", "Kg"), (100, "Kg"))
        self.station.check_permission.assert_called_once_with("read")
        with self.assertRaisesRegex(ValueError, "must be Basket"):
            get_capacity("Kettle", "Basket")
        for qty in (0, -1, float("nan"), float("inf")):
            self.station.capacity_qty = qty
            with self.assertRaisesRegex(ValueError, "positive and finite"):
                get_capacity("Kettle")

    def test_whole_and_disabled(self):
        self.db.get_value.side_effect = lambda dt, *args: int(dt == "UOM")
        self.station.capacity_qty = 1.5
        with self.assertRaisesRegex(ValueError, "whole number"):
            get_capacity("Kettle")
        self.station.disabled = 1
        self.station.capacity_qty = self.station.capacity_uom = None
        CateringWorkstation.validate(self.station)
        with self.assertRaisesRegex(ValueError, "Catering Workstation is disabled"):
            get_capacity("Kettle")

    def test_independent_station(self):
        self.station.workstation = "Catering only"
        CateringWorkstation.validate(self.station)
        self.assertEqual(get_capacity("Catering only"), (100, "Kg"))
        self.db.exists.assert_called_once_with("Catering Workstation", "Catering only")
        for call in self.db.get_value.call_args_list:
            self.assertEqual(call.args[0], "UOM")

    def test_no_standard_link(self):
        docs = definitions()
        field = next(f for f in docs["Catering Workstation"]["fields"] if f["fieldname"] == "workstation")
        self.assertEqual(field["fieldtype"], "Data")
        self.assertNotIn("options", field)
        field.update(fieldtype="Link", options="Workstation")
        self.assertTrue(inspect_schema(docs)["errors"])

    def test_missing_station(self):
        self.db.exists.return_value = False
        with self.assertRaisesRegex(ValueError, "Configure"):
            get_capacity("Kettle")

    def test_migration(self):
        existing = {"Steamer"}
        self.mock("frappe.get_all", return_value=["Kettle", "Steamer", None, ""])
        self.db.get_value.side_effect = lambda dt, name, key: name if name in existing else None
        self.db.exists.return_value = False
        station = Record(name="Kettle", insert=Mock(side_effect=lambda: existing.add("Kettle")))
        new = self.mock("frappe.new_doc", return_value=station)
        execute()
        execute()
        self.db.exists.assert_called_once_with("Catering Workstation", {"workstation": "Kettle"})
        new.assert_called_once_with("Catering Workstation")
        self.assertEqual((station.workstation, station.disabled), ("Kettle", 1))
        self.assertFalse(hasattr(station, "capacity_qty"))

    def test_conflicting_station(self):
        self.mock("frappe.get_all", return_value=["Kettle"])
        self.db.get_value.return_value = "Other"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            execute()
