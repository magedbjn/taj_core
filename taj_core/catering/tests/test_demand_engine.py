import frappe
from frappe.tests.utils import FrappeTestCase
from taj_core.catering.services.demand_engine import calculate_center_demand

class TestDemandEngine(FrappeTestCase):
    def doc(self, adjustments=None, splits=None, buffets=None):
        return frappe._dict({
            "clients":[frappe._dict(client="A",base_persons=500),frappe._dict(client="B",base_persons=300),frappe._dict(client="C",base_persons=200)],
            "buffets": buffets or [frappe._dict(buffet="B1",base_persons=500),frappe._dict(buffet="B2",base_persons=300),frappe._dict(buffet="B3",base_persons=200)],
            "attendance_adjustments": adjustments or [], "location_splits": splits or []})

    def test_base_1000(self):
        r=calculate_center_demand(self.doc()); self.assertEqual(r["effective_persons"],1000)

    def test_client_b_absent_day_8(self):
        a=[frappe._dict(service_period="D8",meal_type="Lunch",scope="Client",client="B",buffet=None,adjustment_type="Closed",value=0)]
        r=calculate_center_demand(self.doc(a),"D8","Lunch"); self.assertEqual(r["effective_persons"],700)

    def test_day_8_lunch_50_percent(self):
        a=[frappe._dict(service_period="D8",meal_type="Lunch",scope="Center",client=None,buffet=None,adjustment_type="Factor %",value=50)]
        self.assertEqual(calculate_center_demand(self.doc(a),"D8","Lunch")["effective_persons"],500)

    def test_client_absent_then_meal_50_percent(self):
        a=[frappe._dict(service_period="D8",meal_type="Lunch",scope="Client",client="B",buffet=None,adjustment_type="Closed",value=0),frappe._dict(service_period="D8",meal_type="Lunch",scope="Center",client=None,buffet=None,adjustment_type="Factor %",value=50)]
        self.assertEqual(calculate_center_demand(self.doc(a),"D8","Lunch")["effective_persons"],350)

    def test_location_split_50_50(self):
        s=[frappe._dict(service_period="D9",meal_type="Breakfast",location="Mina",percent=50),frappe._dict(service_period="D9",meal_type="Breakfast",location="Arafat",percent=50)]
        r=calculate_center_demand(self.doc(splits=s),"D9","Breakfast")
        totals={}
        for x in r["rows"]: totals[x["location"]]=totals.get(x["location"],0)+x["person_qty"]
        self.assertEqual(totals,{"Mina":500.0,"Arafat":500.0})

    def test_closed_buffet_auto_redistribution(self):
        a=[frappe._dict(service_period="D8",meal_type="Lunch",scope="Buffet",client=None,buffet="B2",adjustment_type="Closed",value=0)]
        r=calculate_center_demand(self.doc(a),"D8","Lunch"); by={x["buffet"]:x["person_qty"] for x in r["rows"]}
        self.assertAlmostEqual(by["B1"],714.285714,5); self.assertAlmostEqual(by["B3"],285.714286,5); self.assertNotIn("B2",by)
