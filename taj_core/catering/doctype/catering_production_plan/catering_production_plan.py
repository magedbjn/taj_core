import frappe
from frappe.model.document import Document
from frappe.utils import flt, now


class CateringProductionPlan(Document):
    def validate(self):
        if flt(self.person_qty) <= 0:
            frappe.throw("Person Qty must be greater than zero.")

    @frappe.whitelist()
    def generate_plan(self):
        from taj_core.catering.services.calculation_engine import calculate_menu_plan

        result = calculate_menu_plan(
            menu_name=self.catering_menu,
            person_qty=flt(self.person_qty),
            service_period=self.service_period,
            meal_type=self.meal_type,
        )
        self.set("items", [])
        for idx, row in enumerate(result.get("rows") or [], start=1):
            row["sequence"] = idx
            self.append("items", row)
        self.calculated_on = now()
        self.calculation_status = "Calculated"
        return result
