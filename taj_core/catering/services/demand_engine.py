from collections import defaultdict

import frappe
from frappe.utils import flt


def _matches(row, service_period=None, meal_type=None):
    return (not row.get("service_period") or row.get("service_period") == service_period) and (not row.get("meal_type") or row.get("meal_type") == meal_type)


def _apply(base, adjustment_type, value=0):
    base = flt(base)
    if adjustment_type == "Closed":
        return 0.0
    if adjustment_type == "Factor %":
        return max(0.0, base * flt(value) / 100.0)
    if adjustment_type == "Fixed Persons":
        return max(0.0, flt(value))
    return base


def calculate_center_demand(center_doc, service_period=None, meal_type=None):

    from taj_core.catering.services.linked_demand import (
        uses_linked_demand,
        calculate_linked_demand,
    )

    if uses_linked_demand(center_doc):
        try:
            return calculate_linked_demand(
                center_doc, service_period, meal_type
            )
        except ValueError as exc:
            frappe.throw(str(exc))

    clients = [r for r in (center_doc.get("clients") or []) if r.get("client")]
    buffets = [r for r in (center_doc.get("buffets") or []) if r.get("buffet")]
    adjustments = [r for r in (center_doc.get("attendance_adjustments") or []) if _matches(r, service_period, meal_type)]
    splits = [r for r in (center_doc.get("location_splits") or []) if _matches(r, service_period, meal_type)]

    client_qty = {r.client: flt(r.base_persons) for r in clients}
    center_factor_rules = [r for r in adjustments if r.scope == "Center"]
    client_rules = [r for r in adjustments if r.scope == "Client"]
    buffet_rules = [r for r in adjustments if r.scope == "Buffet"]

    for r in client_rules:
        if r.client in client_qty:
            client_qty[r.client] = _apply(client_qty[r.client], r.adjustment_type, r.value)

    total = sum(client_qty.values())
    for r in center_factor_rules:
        total = _apply(total, r.adjustment_type, r.value)

    matching_splits = [r for r in splits if r.location and flt(r.percent) > 0]
    if matching_splits:
        pct = sum(flt(r.percent) for r in matching_splits)
        if abs(pct - 100.0) > 0.0001:
            frappe.throw("Location Split must total 100% for the selected Service Period / Meal Type.")
        locations = [(r.location, total * flt(r.percent) / 100.0) for r in matching_splits]
    else:
        locations = [(None, total)]

    weights = {r.buffet: max(0.0, flt(r.base_persons)) for r in buffets}
    for r in buffet_rules:
        if r.buffet in weights:
            weights[r.buffet] = _apply(weights[r.buffet], r.adjustment_type, r.value)
    weight_total = sum(weights.values())
    if buffets and total > 0 and weight_total <= 0:
        frappe.throw("All buffet allocations are zero for the selected Service Period / Meal Type.")

    rows = []
    for location, location_qty in locations:
        if not buffets:
            rows.append({"location": location, "buffet": None, "person_qty": location_qty})
            continue
        for buffet, weight in weights.items():
            if weight <= 0:
                continue
            rows.append({"location": location, "buffet": buffet, "person_qty": location_qty * weight / weight_total})

    return {
        "base_persons": sum(flt(r.base_persons) for r in clients),
        "effective_persons": total,
        "clients": client_qty,
        "rows": rows,
    }


def get_center_demand(center, service_period=None, meal_type=None):
    return calculate_center_demand(frappe.get_doc("Catering Center", center), service_period, meal_type)
