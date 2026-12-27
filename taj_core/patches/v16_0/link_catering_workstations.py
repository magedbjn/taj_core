"""Backfill only referenced station names. No plan or recipe is rewritten."""
import frappe


def execute():
    names = set()
    for dt, field in (
        ("Catering Dish", "default_workstation"),
        ("Catering Dish Material", "workstation"),
        ("Catering Dish Operation", "workstation"),
        ("Catering Preparation Method", "default_workstation"),
        ("Catering Preparation Method Material", "workstation"),
        ("Catering Production Profile", "workstation"),
        ("Catering Production Plan Item", "workstation"),
    ):
        names.update(frappe.get_all(dt, pluck=field, distinct=True, order_by=field))

    for name in sorted(filter(None, names)):
        existing = frappe.db.get_value("Catering Workstation", name, "workstation")
        if existing == name:
            continue
        if existing or frappe.db.exists("Catering Workstation", {"workstation": name}):
            frappe.throw(f"Resolve conflicting Catering Workstation mapping for {name} before migration.")
        if not frappe.db.exists("Workstation", name):
            frappe.throw(f"Restore missing ERPNext Workstation {name} before migration.")
        station = frappe.new_doc("Catering Workstation")
        station.workstation = name
        station.disabled = 1
        station.insert()
        if station.name != name:
            frappe.throw(f"Unexpected Catering Workstation name for {name}.")
