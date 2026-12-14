import unittest
from datetime import date, datetime

from taj_core.taj_core.page.taj_owner_dashboard.metrics import period, summarize


class TestOwnerDashboard(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 1, 16)
        self.first, self.last = period(self.today, "3")
        self.items = {code: dict(item_name=code, item_group=group) for code, group in [
            ("FG1", "Finished Goods"), ("FG2", "Ready To Eat"), ("PRE", "Preparation"),
            ("RP-001", "Finished Goods"), ("FILL", "Filling"), ("FG3", "Raw Material")
        ]}

    def summary(self, orders=(), lines=(), outputs=(), rows=(), jobs=()):
        return summarize(self.items, orders, lines, outputs, [{"name": "A"}, {"name": "B"}],
                         rows, jobs, self.first, self.last, self.today)

    def test_range(self):
        self.assertEqual(self.first, date(2025, 11, 1))
        self.assertEqual(period(self.today, "year")[0], date(2026, 1, 1))
        for a, b in [("2026-01-10", "2026-01-01"), ("2026-01-01", "2026-01-17"),
                     ("2020-01-01", "2026-01-16"), ("", "")]:
            with self.assertRaises(ValueError):
                period(self.today, "custom", a, b)

    def test_pouch_unit_alone_is_not_production(self):
        rows = [dict(item_code=c, stock_uom="Pouch", transfer_qty=10) for c in self.items]
        data = self.summary(outputs=rows)
        self.assertEqual(data["produced"], 20)
        self.assertEqual(data["review"], ["FG3"])

    def test_old_partial_order_and_delivered_awaiting_invoice(self):
        orders = [dict(name=n, transaction_date=d, status=s, per_delivered=p, skip_delivery_note=0)
                  for n, d, s, p in [("old", date(2024, 1, 1), "To Deliver", 50),
                                     ("recent", self.today, "To Bill", 100)]]
        lines = [dict(parent=o["name"], item_code="FG1", stock_qty=80, stock_uom="Pouch",
                      conversion_factor=40, delivered_qty=1) for o in orders]
        data = self.summary(orders, lines)
        self.assertEqual((data["new"], data["current"]), (1, 1))
        self.assertEqual(data["pending"], [["FG1", "Pouch", 40]])
        self.assertEqual(data["requested"], [["FG1", "Pouch", 80]])

    def test_surplus_never_offsets_another_product_or_plan(self):
        rows = [dict(parent=p, name=str(i), item_code=c, stock_uom="Pouch",
                     planned_qty=10, produced_qty=n, planned_start_date=datetime(2026, 1, 1))
                for i, (p, c, n) in enumerate([("A", "FG1", 25), ("A", "FG1", 0),
                                               ("A", "FG2", 7), ("B", "FG1", 2)])]
        jobs = [dict(production_plan="A", production_plan_item=r["name"], status="In Process",
                     production_item=r["item_code"], qty=10, planned_end_date=datetime(2026, 1, 10))
                for r in rows[:3]]
        data = self.summary(rows=rows, jobs=jobs)
        self.assertEqual(data["remaining"], 11)
        self.assertEqual(data["plans"][0]["excess"], 5)
        self.assertEqual(data["plans"][0]["late"], 6)
        self.assertEqual(data["plans"][0]["days"], 10)
        self.assertIsNone(data["plans"][1]["days"])
        self.assertEqual(data["plans"][1]["late"], 0)
