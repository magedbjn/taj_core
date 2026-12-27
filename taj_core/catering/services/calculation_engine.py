import math
import frappe
from frappe.utils import flt


EPS = 1e-12
PROCESS_ALIASES = {"": "No Kitchen", "Preparation": "Preparation Only"}

RECIPE_METHODS = {"Full Batch", "Main Material Output", "Total Recipe Load"}


def _recipe_method(dish):
    """Return the simplified recipe calculation method with legacy fallback."""
    method = _val(dish, "recipe_method")
    if method in RECIPE_METHODS:
        return method
    # v5.x compatibility: Partial Batch Allowed was the historical mixed-UOM
    # Kettle model; Full Batch Only was the driver/full-batch model.
    if (_val(dish, "batch_policy") or "") == "Partial Batch Allowed":
        return "Total Recipe Load"
    return "Full Batch"


def _val(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def ratio_qty(basis_qty, qty, for_qty):
    for_qty = flt(for_qty) or 1.0
    return flt(basis_qty) / for_qty * flt(qty)


def apply_expected_increase(base_qty, percent):
    base_qty = flt(base_qty)
    pct = flt(percent)
    inc = base_qty * pct / 100.0
    return base_qty + inc, inc


def round_qty(qty, method):
    qty = flt(qty)
    method = method or "Exact"
    if not math.isfinite(qty):
        raise ValueError("Rounding quantity must be finite.")
    if method not in ("Exact", "Nearest Whole", "Round Up", "Half Round", "Round Down"):
        raise ValueError(f"Unsupported rounding method: {method}")
    if method == "Nearest Whole":
        # Standard half-up to a whole operational pack: 1.49 -> 1, 1.50 -> 2.
        return float(math.floor(qty + 0.5 + EPS))
    if method == "Round Up":
        return float(math.ceil(qty - EPS))
    if method == "Half Round":
        # Round UP to the next half unit: 4.01 -> 4.5, 4.5 -> 4.5, 4.51 -> 5.0.
        return float(math.ceil((qty - EPS) * 2.0) / 2.0)
    if method == "Round Down":
        return float(math.floor(qty + EPS))
    return qty


def package_result(required_qty, base_uom, target_uom=None, content_qty=0, content_uom=None, rounding="Exact"):
    required_qty = flt(required_qty)
    if not math.isfinite(required_qty) or required_qty < 0:
        raise ValueError("Package requirement must be finite and non-negative.")
    if not target_uom or target_uom == base_uom:
        out = round_qty(required_qty, "Round Up" if base_uom and frappe.db.get_value("UOM", base_uom, "must_be_whole_number") else rounding)
        return {
            "qty": out, "uom": base_uom,
            "display": f"{out:g} {base_uom or ''}".strip(),
            "base_equivalent": out, "difference_qty": out - required_qty, "complete": True,
        }
    content_qty = flt(content_qty)
    if not math.isfinite(content_qty) or content_qty <= 0 or not content_uom or content_uom != base_uom:
        return {
            "qty": 0.0, "uom": target_uom, "display": f"INCOMPLETE: {target_uom}",
            "base_equivalent": 0.0, "difference_qty": -required_qty, "complete": False,
        }
    raw = required_qty / content_qty
    out = round_qty(raw, "Round Up" if frappe.db.get_value("UOM", target_uom, "must_be_whole_number") else rounding)
    equiv = out * content_qty
    if not math.isfinite(equiv):
        raise ValueError("Package equivalent must be finite.")
    return {
        "qty": out, "uom": target_uom, "display": f"{out:g} {target_uom}",
        "base_equivalent": equiv, "difference_qty": equiv - required_qty, "complete": True,
    }


def _none_package():
    return {"qty": 0.0, "uom": None, "display": "-", "base_equivalent": 0.0, "difference_qty": 0.0, "complete": True}


def _packaging_rule(required, target_uom, base_uom, rounding):
    if required is False or required == 0:
        return "No"
    return f"{target_uom or base_uom or 'Base UOM'} · {rounding or 'Exact'}"


def _operational_pack_result(required_qty, base_uom, target_uom=None, content_qty=0, content_uom=None, rounding="Nearest Whole"):
    """Package result used by per-person Kettle recipes and historical cooking output.

    It supports the legacy operational Pouch/Basket display without making it a
    global UOM conversion.  If the required Pouch quantity is below half a Basket,
    the report shows Pouch directly.  Otherwise it shows the rounded Basket count
    plus the pouch delta, e.g. ``6 Basket -7 Pouch``.
    """
    required_qty = flt(required_qty)
    base_uom = base_uom or ""
    target_uom = target_uom or base_uom

    if not target_uom or target_uom == base_uom:
        shown_qty = float(math.ceil(required_qty - EPS)) if base_uom.lower() == "pouch" and required_qty > 0 else required_qty
        return {
            "qty": shown_qty, "uom": base_uom,
            "display": f"{shown_qty:g} {base_uom}".strip(),
            "base_equivalent": shown_qty, "difference_qty": shown_qty - required_qty,
            "complete": True, "delta_qty": 0.0, "delta_uom": None,
        }

    content_qty = flt(content_qty)
    if content_qty <= 0 or not content_uom or content_uom != base_uom:
        return {
            "qty": None, "uom": target_uom, "display": "—",
            "base_equivalent": None, "difference_qty": None, "complete": False,
            "delta_qty": None, "delta_uom": None,
        }

    raw = required_qty / content_qty
    pack_qty = round_qty(raw, rounding or "Nearest Whole")
    if required_qty > 0 and pack_qty <= 0:
        pack_qty = 1.0

    # Historical Pouch display: small quantities remain Pouch instead of forcing a Basket.
    if base_uom.lower() == "pouch" and target_uom.lower() == "basket":
        pouch_required = int(math.ceil(required_qty - EPS)) if required_qty > 0 else 0
        half_capacity = content_qty / 2.0
        if pouch_required == 0 or pouch_required < half_capacity:
            return {
                "qty": float(pouch_required), "uom": base_uom,
                "display": f"{pouch_required:g} {base_uom}",
                "base_equivalent": float(pouch_required),
                "difference_qty": float(pouch_required) - required_qty,
                "complete": True, "delta_qty": 0.0, "delta_uom": base_uom,
            }
        received_base = pack_qty * content_qty
        delta = float(pouch_required) - received_base
        delta_text = ""
        if delta > EPS:
            delta_text = f" +{delta:g} {base_uom}"
        elif delta < -EPS:
            delta_text = f" {delta:g} {base_uom}"
        return {
            "qty": float(pouch_required), "uom": base_uom,
            "display": f"{pack_qty:g} {target_uom}{delta_text}".strip(),
            "base_equivalent": float(pouch_required), "difference_qty": float(pouch_required) - required_qty,
            "complete": True, "delta_qty": delta, "delta_uom": base_uom,
        }

    equiv = pack_qty * content_qty
    return {
        "qty": pack_qty, "uom": target_uom,
        "display": f"{pack_qty:g} {target_uom}".strip(),
        "base_equivalent": equiv, "difference_qty": equiv - required_qty,
        "complete": True, "delta_qty": 0.0, "delta_uom": None,
    }


def _pouch_basket_display(qty, uom, content_qty):
    """Display full baskets plus loose whole Pouches, not rounded baskets."""
    if (uom or "").lower() == "pouch" and content_qty > 0 and float(content_qty).is_integer():
        baskets, loose = divmod(int(round(qty)), int(content_qty))
        return " + ".join(part for part in (
            f"{baskets} Basket" if baskets else "", f"{loose} {uom}" if loose else ""
        ) if part) or f"0 {uom}"
    return f"{qty:.10g} {uom}"


def _material_operational_packaging(row, qty, base_uom):
    purchase = _none_package()
    issue = _none_package()
    if int(flt(_val(row, "include_in_purchase") if _val(row, "include_in_purchase") is not None else 1)):
        purchase = package_result(
            qty, base_uom, _val(row, "purchase_uom") or base_uom,
            _val(row, "purchase_pack_qty"), _val(row, "purchase_pack_content_uom"),
            _val(row, "purchase_rounding") or "Nearest Whole",
        )
    if uses_purchase_for_issue(row, material=True):
        return purchase, purchase.copy()
    if int(flt(_val(row, "include_in_warehouse_issue") if _val(row, "include_in_warehouse_issue") is not None else 1)):
        issue = _operational_pack_result(
            qty, base_uom, _val(row, "issue_uom") or base_uom,
            _val(row, "issue_conversion_qty"), _val(row, "issue_conversion_uom"),
            _val(row, "issue_rounding") or "Nearest Whole",
        )
    return purchase, issue


def _issue_pack_result(qty, base_uom, target_uom=None, content_qty=0, content_uom=None, rounding="Exact"):
    # Apply explicit issue rounding even for identical UOMs.
    if not target_uom or target_uom == base_uom:
        required = flt(qty)
        issued = round_qty(required, "Round Up" if base_uom and frappe.db.get_value("UOM", base_uom, "must_be_whole_number") else rounding)
        return {
            "qty": issued,
            "uom": base_uom,
            "display": f"{issued:g} {base_uom or ''}".strip(),
            "base_equivalent": issued,
            "difference_qty": issued - required,
            "complete": True,
        }
    # Basket is an operational display, not a stock issue UOM for Pouch.
    if (base_uom or "").lower() == "pouch" and (target_uom or "").lower() == "basket":
        return _operational_pack_result(qty, base_uom, target_uom, content_qty, content_uom, "Nearest Whole")
    return package_result(qty, base_uom, target_uom, content_qty, content_uom, rounding)


def _dish_packaging(dish, qty, base_uom):
    purchase = _none_package()
    issue = _none_package()
    if int(flt(_val(dish, "purchase_required") if _val(dish, "purchase_required") is not None else 1)):
        purchase = package_result(
            qty, base_uom, _val(dish, "purchase_uom"), _val(dish, "purchase_pack_qty"),
            _val(dish, "purchase_pack_content_uom"), _val(dish, "purchase_rounding") or "Exact",
        )
    if uses_purchase_for_issue(dish):
        return purchase, purchase.copy()
    if int(flt(_val(dish, "issue_required") if _val(dish, "issue_required") is not None else 1)):
        issue = _issue_pack_result(
            qty, base_uom, _val(dish, "issue_uom"), _val(dish, "issue_conversion_qty"),
            _val(dish, "issue_conversion_uom"), _val(dish, "issue_rounding") or "Exact",
        )
    return purchase, issue


def _material_packaging(row, qty, base_uom, prefix=""):
    if prefix == "profile":
        purchase = package_result(qty, base_uom, _val(row, "purchase_uom"), _val(row, "purchase_content_qty"), _val(row, "purchase_content_uom"), _val(row, "purchase_rounding") or "Exact")
        issue = _issue_pack_result(qty, base_uom, _val(row, "issue_uom"), _val(row, "issue_content_qty"), _val(row, "issue_content_uom"), _val(row, "issue_rounding") or "Exact")
        if not int(flt(_val(row, "include_in_purchase") if _val(row, "include_in_purchase") is not None else 1)):
            purchase = _none_package()
        if not int(flt(_val(row, "include_in_issue") if _val(row, "include_in_issue") is not None else 1)):
            issue = _none_package()
        return purchase, issue
    purchase = package_result(qty, base_uom, _val(row, "purchase_uom"), _val(row, "purchase_pack_qty"), _val(row, "purchase_pack_content_uom"), _val(row, "purchase_rounding") or "Exact")
    if uses_purchase_for_issue(row, material=True):
        return purchase, purchase.copy()
    issue = _issue_pack_result(qty, base_uom, _val(row, "issue_uom"), _val(row, "issue_conversion_qty"), _val(row, "issue_conversion_uom"), _val(row, "issue_rounding") or "Exact")
    if not int(flt(_val(row, "include_in_purchase") if _val(row, "include_in_purchase") is not None else 1)):
        purchase = _none_package()
    if not int(flt(_val(row, "include_in_warehouse_issue") if _val(row, "include_in_warehouse_issue") is not None else 1)):
        issue = _none_package()
    return purchase, issue


def _batch_output_plan(dish, driver_production_qty, driver_serving_qty, driver_serving_for_qty, batch_factor, exact_qty_per_batch=0, exact_output_uom=None):
    """Return final cooked output planning without treating the dish name as a raw material.

    Exact batch yield wins when known. Otherwise the engine may estimate output units
    from the produced person-equivalent and Approx. Persons / Output UOM. Cooked
    weight is informational only and never drives raw-material demand.
    """
    output_uom = exact_output_uom or _val(dish, "output_uom")
    exact_qty_per_batch = flt(exact_qty_per_batch)
    output_qty = 0.0
    output_basis = None
    produced_person_equivalent = 0.0

    per_person_driver = flt(driver_serving_qty) / (flt(driver_serving_for_qty) or 1.0)
    if per_person_driver > 0:
        produced_person_equivalent = flt(driver_production_qty) / per_person_driver

    if exact_qty_per_batch > 0 and output_uom:
        output_qty = exact_qty_per_batch * flt(batch_factor)
        output_basis = "Exact Batch Yield"
    elif output_uom and flt(_val(dish, "output_person_capacity")) > 0 and produced_person_equivalent > 0:
        raw = produced_person_equivalent / flt(_val(dish, "output_person_capacity"))
        full_units = int(flt(_val(dish, "output_full_units_only") if _val(dish, "output_full_units_only") is not None else 1))
        output_qty = float(math.ceil(raw - EPS)) if full_units and raw > 0 else raw
        output_basis = "Approx Person Capacity"

    approx_weight = flt(_val(dish, "output_approx_weight_qty"))
    approx_weight_uom = _val(dish, "output_approx_weight_uom")
    return {
        "qty": output_qty,
        "uom": output_uom,
        "basis": output_basis,
        "produced_person_equivalent": produced_person_equivalent,
        "person_capacity": flt(_val(dish, "output_person_capacity")),
        "approx_weight_qty": approx_weight,
        "approx_weight_uom": approx_weight_uom,
        "approx_total_weight_qty": output_qty * approx_weight if output_qty and approx_weight else 0.0,
    }


def _row(kind, dish, **kw):
    d = {
        "row_kind": kind, "dish": _val(dish, "name") or _val(dish, "dish_name"),
        "item_code": None, "item_name": None, "item_name_arabic": None,
        "material_role": None, "calculation_basis": None,
        "base_demand_qty": 0.0, "increase_qty": 0.0, "effective_demand_qty": 0.0, "demand_uom": None,
        "production_qty": 0.0, "production_uom": None,
        "purchase_qty": 0.0, "purchase_uom": None, "purchase_display": "-",
        "issue_qty": 0.0, "issue_uom": None, "issue_display": "-",
        "rounding_difference_qty": 0.0, "rounding_difference_uom": None,
        "batch_size": 0.0, "batch_uom": None, "batch_display": None, "runs": 0, "hide_runs": 0,
        "purchase_required": None, "purchase_rule": None, "issue_required": None, "issue_rule": None,
        "temperature_c": 0.0, "cooking_time_minutes": 0.0, "workstation": None,
        "output_qty": 0.0, "output_uom": None, "output_basis": None,
        "output_person_capacity": 0.0, "output_approx_weight_qty": 0.0, "output_approx_weight_uom": None,
        "output_approx_total_weight_qty": 0.0, "produced_person_equivalent": 0.0,
        "note": "",
    }
    d.update(kw)
    d["exact_qty"] = d.get("effective_demand_qty", 0)
    d["exact_uom"] = d.get("demand_uom")
    d["receiving_qty"] = d.get("issue_qty", 0)
    d["receiving_uom"] = d.get("issue_uom")
    d["receiving_display"] = d.get("issue_display", "-")
    return d


def _attach_cycle_details(result, loads, capacity, uom, duration, material_cycles=None):
    result.update(cycle_loads=loads, capacity_qty=capacity, capacity_uom=uom,
                  total_cooking_time_minutes=len(loads) * duration)
    if result.get("production_mode") == "Batch Cook":
        rows = result.get("rows") or []
        owner = next((row for row in rows if row.get("material_role") == "Main Driver"), None)
        if owner is not None:
            for row in rows:
                if row is not owner:
                    row.update(output_qty=None, output_uom=None, output_basis=None, runs=None, hide_runs=1)
    if result.get("production_mode") == "Batch Cook" and loads:
        total = math.fsum(loads)
        if total <= 0:
            raise ValueError("Batch cycle load must be positive.")
        result["cycle_materials"] = []
        for idx, row in enumerate(result.get("rows", [])):
            qty = row.get("production_qty")
            if qty is None:
                raise ValueError("Cannot allocate unknown material production quantity to cycles.")
            qty = float(qty)
            if not math.isfinite(qty) or qty < 0:
                raise ValueError("Invalid material production quantity.")
            if material_cycles is None:
                quantities = [qty * load / total for load in loads[:-1]]
                quantities.append(max(0.0, qty - math.fsum(quantities)))
            else:
                quantities = material_cycles[idx]
            unit = row.get("production_uom")
            if unit and frappe.db.get_value("UOM", unit, "must_be_whole_number"):
                # Never silently round a recipe or overload a cycle.
                if any(not math.isclose(amount, round(amount), rel_tol=0, abs_tol=EPS) for amount in quantities):
                    raise ValueError(f"{row.get('item_code')}: cycle quantities must be whole {unit}; adjust the recipe or batch size.")
                quantities = [int(round(amount)) for amount in quantities]
            result["cycle_materials"].append({
                "item_code": row.get("item_code"),
                "uom": row.get("production_uom"),
                "quantities": quantities,
            })
            groups = []
            for amount in quantities:
                if groups and math.isclose(groups[-1][0], amount, rel_tol=0, abs_tol=EPS):
                    groups[-1][1] += 1
                else:
                    groups.append([amount, 1])
            summary = " + ".join(f"{count} x {amount:.10g}" if count > 1 else f"{amount:.6g}" for amount, count in groups)
            note = f"Material per cycle (in order): {summary} {row.get('production_uom') or ''}"
            row["note"] = " | ".join(filter(None, [row.get("note"), note]))
    if result.get("rows") and loads:
        # Persist the operational summary through the existing plan row note.
        # Compress repeated full cycles so large plans remain readable.
        groups = []
        for load in loads:
            if groups and math.isclose(groups[-1][0], load, rel_tol=0, abs_tol=EPS):
                groups[-1][1] += 1
            else:
                groups.append([load, 1])
        summary = " + ".join(f"{count} x {load:g}" if count > 1 else f"{load:g}" for load, count in groups)
        row = next((r for r in result["rows"] if r.get("material_role") == "Main Driver"), result["rows"][0])
        note = f"Cycles: {summary} {uom} | Capacity: {capacity:g} {uom} | Total cooking: {len(loads) * duration:g} min"
        row["note"] = " | ".join(filter(None, [row.get("note"), note]))
    return result


def _capacity_loads(total, capacity, runs):
    return [min(capacity, max(0.0, total - i * capacity)) for i in range(runs or 0)]


def _workstation_cycle(dish, quantity, uom):
    """Calculate cycles consistently for heating and steaming."""
    capacity = flt(_val(dish, "_resolved_capacity_qty"))
    capacity_uom = _val(dish, "_resolved_capacity_uom")
    if not math.isfinite(capacity) or capacity < 0:
        raise ValueError("Invalid workstation capacity.")
    if capacity > 0 and quantity > 0 and capacity_uom == uom:
        return math.ceil(quantity / capacity - EPS), capacity, capacity_uom
    return None


def uses_purchase_for_issue(row, *, material=False):
    """An inactive side suspends the link without losing the user's preference."""
    flags = ("include_in_purchase", "include_in_warehouse_issue") if material else ("purchase_required", "issue_required")
    return bool(flt(_val(row, "use_purchase_uom_for_issue"))) and all(
        _val(row, key) is None or int(flt(_val(row, key))) for key in flags
    )


def _link_issue(row):
    # Only applied to detached calculations. Persisted issue fields remain independent.
    for dest, source in (("issue_uom", "purchase_uom"), ("issue_conversion_qty", "purchase_pack_qty"),
                         ("issue_conversion_uom", "purchase_pack_content_uom"), ("issue_rounding", "purchase_rounding")):
        if isinstance(row, dict):
            row[dest] = _val(row, source)
        else:
            setattr(row, dest, _val(row, source))


def _refresh_recipe_material_uoms(dish):
    """Resolve current Item conversions on a detached calculation document."""
    from taj_core.catering.services.purchase_requirements import item_uom_ratio

    def assign(row, key, value):
        if isinstance(row, dict):
            row[key] = value
        else:
            setattr(row, key, value)

    def enabled(row, key):
        value = _val(row, key)
        return value is None or bool(int(flt(value)))

    for row in _val(dish, "materials") or []:
        item = frappe.get_doc("Item", _val(row, "material_item"))
        item.check_permission("read")
        if item.disabled:
            raise ValueError(f"Disabled recipe material: {item.name}")
        base = _val(row, "uom")
        if (base or "").lower() == "pouch":
            try:
                assign(row, "_display_basket_qty", float(item_uom_ratio(item, base, "Basket")))
            except ValueError:
                pass  # No configured basket size; display actual Pouches.
        if enabled(row, "include_in_purchase"):
            unit = item.purchase_uom or item.stock_uom
            assign(row, "purchase_uom", unit)
            assign(row, "purchase_pack_qty", float(item_uom_ratio(item, base, unit)))
            assign(row, "purchase_pack_content_uom", base)
        if uses_purchase_for_issue(row, material=True):
            _link_issue(row)
        elif enabled(row, "include_in_warehouse_issue"):
            unit = _val(row, "issue_uom") or base
            assign(row, "issue_uom", unit)
            assign(row, "issue_conversion_qty", float(item_uom_ratio(item, base, unit)))
            assign(row, "issue_conversion_uom", base)


def calculate_dish_doc(dish, person_qty=1.0, serving_override=None, profile_name=None, demand_factor=1.0):
    if "[HISTORICAL RECIPE PENDING]" in (_val(dish, "cooking_instructions") or ""):
        raise ValueError("Historical recipe requires operational approval: " + str(_val(dish, "dish_name")))
    person_qty = flt(person_qty)
    demand_factor = flt(demand_factor)
    if not math.isfinite(person_qty) or person_qty < 0:
        raise ValueError("Person Qty must be finite and non-negative")
    if not math.isfinite(demand_factor) or demand_factor < 0:
        raise ValueError("Demand Factor must be finite and non-negative")

    # Dish adjustments are converted to an equivalent demand factor
    # before any production, material, packaging, run or output
    # calculation. This keeps the complete downstream pipeline
    # internally consistent.
    person_qty = person_qty * demand_factor
    if not math.isfinite(person_qty):
        raise ValueError("Adjusted person quantity must be finite")

    mode = PROCESS_ALIASES.get(_val(dish, "production_mode") or "", _val(dish, "production_mode") or "No Kitchen")
    # Resolve current equipment capacity on every calculation, not from saved dish values.
    if mode in {"Heat / Reheat", "Cook / Steam"} or (
        mode == "Batch Cook" and not (profile_name or _val(dish, "default_production_profile"))
        and _recipe_method(dish) in {"Main Material Output", "Total Recipe Load"}
    ):
        from taj_core.catering.doctype.catering_workstation.catering_workstation import get_dish_capacity
        expected = _val(dish, "output_uom") if mode == "Cook / Steam" else None
        qty, uom = get_dish_capacity(dish, expected)
        dish = dict(dish) if isinstance(dish, dict) else dish.as_dict()
        dish.update(_resolved_capacity_qty=qty, _resolved_capacity_uom=uom)
        if mode == "Batch Cook" and _recipe_method(dish) == "Total Recipe Load" and not _val(dish, "output_container_capacity_uom"):
            dish["output_container_capacity_uom"] = uom
    flow = "Direct Item" if mode == "No Kitchen" else "Produced Dish"
    result = {
        "dish": _val(dish, "name") or _val(dish, "dish_name"), "dish_name": _val(dish, "dish_name"),
        "dish_flow": flow, "production_mode": mode, "person_qty": person_qty,
        "rows": [], "runs": 0, "output_qty": 0, "output_uom": None,
    }

    if mode == "Batch Cook":
        selected_profile = profile_name or _val(dish, "default_production_profile")
        if selected_profile:
            return _calculate_batch_dish(dish, person_qty, selected_profile)
        import copy
        dish = copy.deepcopy(dish)
        _refresh_recipe_material_uoms(dish)
        method = _recipe_method(dish)
        if method == "Total Recipe Load":
            return _calculate_partial_batch_dish(dish, person_qty)
        if method == "Main Material Output":
            return _calculate_main_material_output_dish(dish, person_qty)
        return _calculate_inline_batch_dish(dish, person_qty)

    serving = serving_override or {}
    sq = flt(serving.get("serving_qty") if isinstance(serving, dict) else None) or flt(_val(dish, "serving_qty"))
    su = (serving.get("serving_uom") if isinstance(serving, dict) else None) or _val(dish, "serving_uom")
    sfq = flt(serving.get("serving_for_qty") if isinstance(serving, dict) else None) or flt(_val(dish, "serving_for_qty")) or 1
    sfu = (serving.get("serving_for_uom") if isinstance(serving, dict) else None) or _val(dish, "serving_for_uom") or "Person"
    kitchen_issue_uom = _val(dish, "issue_uom")
    kitchen_rounding = _val(dish, "issue_rounding")
    # Work on a detached mapping so preview never changes the saved recipe.
    from taj_core.catering.services.purchase_requirements import item_uom_ratio
    dish = dict(dish) if isinstance(dish, dict) else dish.as_dict()
    if any(int(flt(_val(dish, flag) if _val(dish, flag) is not None else 1))
           for flag in ("purchase_required", "issue_required")):
        item = frappe.get_doc("Item", _val(dish, "item_code"))
        item.check_permission("read")
        if item.disabled:
            raise ValueError(f"Disabled Item: {item.name}")
        if int(flt(_val(dish, "purchase_required") if _val(dish, "purchase_required") is not None else 1)):
            target = item.purchase_uom or item.stock_uom
            dish.update(purchase_uom=target, purchase_pack_qty=float(item_uom_ratio(item, su, target)),
                        purchase_pack_content_uom=su)
        if uses_purchase_for_issue(dish):
            _link_issue(dish)
        elif int(flt(_val(dish, "issue_required") if _val(dish, "issue_required") is not None else 1)):
            target = kitchen_issue_uom = _val(dish, "issue_uom") or item.stock_uom
            dish.update(issue_uom=target, issue_conversion_qty=float(item_uom_ratio(item, su, target)),
                        issue_conversion_uom=su)

    if sfu != "Person":
        raise ValueError("Current demand engine expects the serving denominator to be Person.")

    base = ratio_qty(person_qty, sq, sfq)
    effective, inc = apply_expected_increase(base, _val(dish, "expected_increase_percent"))
    production_qty = effective
    output_qty = 0.0
    output_uom = None
    runs = 0
    batch_size = 0.0
    batch_uom = None
    workstation = _val(dish, "default_workstation")
    temperature = flt(_val(dish, "default_temperature"))
    time = flt(_val(dish, "default_duration_minutes"))

    if mode == "No Kitchen":
        purchase, issue = _dish_packaging(dish, effective, su)
        result["rows"].append(_row(
            "Direct Item", dish,
            item_code=_val(dish, "item_code"), item_name=_val(dish, "dish_name"), item_name_arabic=_val(dish, "dish_name_arabic"),
            base_demand_qty=base, increase_qty=inc, effective_demand_qty=effective, demand_uom=su,
            purchase_qty=purchase["qty"], purchase_uom=purchase["uom"], purchase_display=purchase["display"],
            issue_qty=issue["qty"], issue_uom=issue["uom"], issue_display=issue["display"],
            rounding_difference_qty=issue["difference_qty"], rounding_difference_uom=su,
            purchase_required=int(flt(_val(dish, "purchase_required") if _val(dish, "purchase_required") is not None else 1)),
            purchase_rule=_packaging_rule(int(flt(_val(dish, "purchase_required") if _val(dish, "purchase_required") is not None else 1)), _val(dish, "purchase_uom"), su, _val(dish, "purchase_rounding")),
            issue_required=int(flt(_val(dish, "issue_required") if _val(dish, "issue_required") is not None else 1)),
            issue_rule=_packaging_rule(int(flt(_val(dish, "issue_required") if _val(dish, "issue_required") is not None else 1)), _val(dish, "issue_uom"), su, _val(dish, "issue_rounding")),
            note=_val(dish, "cooking_instructions") or "", hide_runs=1,
        ))
        return result

    if mode == "Heat / Reheat":
        # Round executable input before calculating handling containers, not to a full basket.
        input_qty = effective
        if su and frappe.db.get_value("UOM", su, "must_be_whole_number"):
            input_qty = round_qty(effective, "Round Up")
        elif (kitchen_issue_uom or su) == su and kitchen_rounding == "Round Up":
            input_qty = round_qty(effective, "Round Up")
        handling = package_result(
            input_qty, su, _val(dish, "handling_uom"), _val(dish, "handling_content_qty"),
            _val(dish, "handling_content_uom"), "Round Up",
        )
        # Handling units are capacity/containers. Do not inflate food qty just because last basket may be partial.
        production_qty = input_qty
        handling_qty = handling["qty"] if handling["complete"] else 0
        handling_uom = handling["uom"]
        if int(flt(_val(dish, "input_qtyuom_same_as_output"))):
            output_qty, output_uom = handling_qty, handling_uom
        else:
            cap_qty = flt(_val(dish, "output_container_capacity_qty")); cap_uom = _val(dish, "output_container_capacity_uom"); ou = _val(dish, "output_uom")
            if ou and cap_qty > 0 and cap_uom == su:
                raw = input_qty / cap_qty
                output_qty = math.ceil(raw - EPS) if int(flt(_val(dish, "output_full_units_only") if _val(dish, "output_full_units_only") is not None else 1)) else raw
                output_uom = ou
                if int(flt(_val(dish, "output_full_units_only") if _val(dish, "output_full_units_only") is not None else 1)):
                    production_qty = output_qty * cap_qty
        if _val(dish, "_resolved_capacity_uom") == su:
            cycle = _workstation_cycle(dish, input_qty, su)
        elif _val(dish, "_resolved_capacity_uom") == handling_uom:
            cycle = _workstation_cycle(dish, handling_qty, handling_uom)
        else:
            raise ValueError("Heat / Reheat capacity UOM must match Serving or Handling UOM.")
        if cycle:
            runs, batch_size, batch_uom = cycle

    elif mode in {"Preparation Only", "Cook / Steam"}:
        ou = _val(dish, "output_uom"); cap_qty = flt(_val(dish, "output_container_capacity_qty")); cap_uom = _val(dish, "output_container_capacity_uom")
        if ou and cap_qty > 0 and cap_uom == su:
            raw = effective / cap_qty
            full = int(flt(_val(dish, "output_full_units_only") if _val(dish, "output_full_units_only") is not None else 1))
            output_qty = math.ceil(raw - EPS) if full else raw
            output_uom = ou
            production_qty = output_qty * cap_qty if full else effective
        if mode == "Cook / Steam":
            cycle = _workstation_cycle(dish, output_qty, output_uom)
            if cycle:
                runs, batch_size, batch_uom = cycle

    purchase, issue = _dish_packaging(dish, production_qty, su)
    result["runs"] = runs; result["output_qty"] = output_qty; result["output_uom"] = output_uom
    # Simple dish: one summary row. Output is NOT repeated as a second row.
    result["rows"].append(_row(
        "Ingredient", dish,
        item_code=_val(dish, "item_code"), item_name=_val(dish, "dish_name"), item_name_arabic=_val(dish, "dish_name_arabic"),
        base_demand_qty=base, increase_qty=inc, effective_demand_qty=effective, demand_uom=su,
        production_qty=production_qty, production_uom=su,
        purchase_qty=purchase["qty"], purchase_uom=purchase["uom"], purchase_display=purchase["display"],
        issue_qty=issue["qty"], issue_uom=issue["uom"], issue_display=issue["display"],
        purchase_required=int(flt(_val(dish, "purchase_required") if _val(dish, "purchase_required") is not None else 1)),
        purchase_rule=_packaging_rule(int(flt(_val(dish, "purchase_required") if _val(dish, "purchase_required") is not None else 1)), _val(dish, "purchase_uom"), su, _val(dish, "purchase_rounding")),
        issue_required=int(flt(_val(dish, "issue_required") if _val(dish, "issue_required") is not None else 1)),
        issue_rule=_packaging_rule(int(flt(_val(dish, "issue_required") if _val(dish, "issue_required") is not None else 1)), _val(dish, "issue_uom"), su, _val(dish, "issue_rounding")),
        rounding_difference_qty=issue["difference_qty"], rounding_difference_uom=su,
        batch_size=batch_size, batch_uom=batch_uom, runs=runs,
        temperature_c=temperature, cooking_time_minutes=time, workstation=workstation,
        output_qty=output_qty, output_uom=output_uom,
        note=_val(dish, "cooking_instructions") or "",
    ))
    if mode == "Heat / Reheat" and (su or "").lower() == "pouch" and batch_uom == su and _val(dish, "handling_uom") == "Basket":
        basket_qty = flt(_val(dish, "handling_content_qty"))
        row = result["rows"][0]
        if row["issue_uom"] == su:
            row["issue_display"] = row["receiving_display"] = _pouch_basket_display(row["issue_qty"], su, basket_qty)
        if runs:
            row["batch_display"] = _pouch_basket_display(min(batch_size, production_qty), su, basket_qty)
            last_qty = production_qty - (runs - 1) * batch_size
            row["note"] = " | ".join(filter(None, [row["note"], "Last run: " + _pouch_basket_display(last_qty, su, basket_qty)]))
    if mode in {"Heat / Reheat", "Cook / Steam"}:
        load = (production_qty if _val(dish, "_resolved_capacity_uom") == su else handling_qty) if mode == "Heat / Reheat" else output_qty
        capacity = flt(_val(dish, "_resolved_capacity_qty"))
        capacity_uom = _val(dish, "_resolved_capacity_uom")
        loads = [min(capacity, max(0.0, load - i * capacity)) for i in range(runs)]
        _attach_cycle_details(result, loads, capacity, capacity_uom, time)
    return result


def _driver_batch_capacity(profile):
    serving_uom = _val(profile, "driver_serving_uom"); batch_uom = _val(profile, "driver_batch_uom"); batch_qty = flt(_val(profile, "driver_batch_qty"))
    if batch_uom == serving_uom:
        return batch_qty
    content = flt(_val(profile, "driver_pack_content_qty")); content_uom = _val(profile, "driver_pack_content_uom")
    if content > 0 and content_uom == serving_uom:
        return batch_qty * content
    raise ValueError("Production Profile driver batch conversion is incomplete.")


def _inline_main_driver(dish):
    drivers = [m for m in (_val(dish, "materials", []) or []) if (_val(m, "material_role") or "") == "Main Driver"]
    if len(drivers) != 1:
        raise ValueError("Batch Cook requires exactly one Main Driver material in Recipe / Materials.")
    return drivers[0]


def _inline_driver_batch_capacity(driver):
    """Return one full batch capacity in the Main Driver serving UOM when known.

    A missing conversion is valid for operational recipes such as Chicken Rendang,
    where the kitchen knows "11 Carton / Kettle" but carton piece count varies by
    chicken size. In that case the caller may size runs from cooked-output person
    capacity instead of inventing a Carton -> Piece conversion.
    """
    serving_uom = _val(driver, "uom")
    batch_uom = _val(driver, "full_batch_uom")
    batch_qty = flt(_val(driver, "full_batch_qty"))
    if batch_uom == serving_uom:
        return batch_qty
    content = flt(_val(driver, "full_batch_content_qty"))
    content_uom = _val(driver, "full_batch_content_uom")
    if content > 0 and content_uom == serving_uom:
        return batch_qty * content
    return 0.0


def _batch_unit_packaging(row, batch_qty_total, batch_uom):
    """Convert operational batch quantity to actual Item purchase/issue UOMs."""
    from taj_core.catering.services.purchase_requirements import item_uom_ratio

    item = frappe.get_doc("Item", _val(row, "material_item"))
    item.check_permission("read")
    purchase, issue = _none_package(), _none_package()
    if int(flt(_val(row, "include_in_purchase", 1))):
        target = item.purchase_uom or item.stock_uom
        factor = float(item_uom_ratio(item, batch_uom, target))
        purchase = package_result(batch_qty_total, batch_uom, target, factor, batch_uom,
                                  _val(row, "purchase_rounding") or "Exact")
    if uses_purchase_for_issue(row, material=True):
        return purchase, purchase.copy()
    if int(flt(_val(row, "include_in_warehouse_issue", 1))):
        target = _val(row, "issue_uom") or item.stock_uom
        factor = float(item_uom_ratio(item, batch_uom, target))
        issue = _issue_pack_result(batch_qty_total, batch_uom, target, factor, batch_uom,
                                   _val(row, "issue_rounding") or "Exact")
    return purchase, issue


def _verified_recipe_load(material, qty, uom, load_uom):
    if uom == load_uom:
        factor = 1.0
    else:
        factor = flt(_val(material, "recipe_load_conversion_factor"))
        declared_uom = _val(material, "recipe_load_conversion_uom")
        if not factor and not declared_uom:
            from taj_core.catering.services.purchase_requirements import item_uom_ratio
            item = frappe.get_doc("Item", _val(material, "material_item"))
            item.check_permission("read")
            try:
                factor = float(item_uom_ratio(item, load_uom, uom))
            except ValueError:
                factor = 0.0
            declared_uom = load_uom
        if declared_uom != load_uom or not math.isfinite(factor) or factor <= 0:
            raise ValueError(f"Recipe Material {_val(material, 'material_item')}: verified load conversion to {load_uom} required.")
    load = qty * factor
    if not math.isfinite(load) or load < 0:
        raise ValueError("Invalid recipe load.")
    return load


def _calculate_main_material_output_dish(dish, person_qty):
    """Recipe where one Main Driver determines final output containers.

    This is the clean model for rice-family recipes such as Nasi Putih:
      * recipe materials keep truthful per-person demand;
      * Main Driver Qty / Output UOM determines final output count;
      * each material may optionally define Qty / Output UOM for production/batch display;
      * workstation capacity is final Output UOM units per run.

    Example at 3,078 persons:
      Rice 0.106 Kg/person, 2.5 Kg/Chafing Dish -> 131 Chafing Dish
      Water 0.212 L/person, 5 L/Chafing Dish -> 655 L production
      Rice Steamer 20 Chafing Dish/run -> 7 runs.
    """
    materials = list(_val(dish, "materials", []) or [])
    if not materials:
        raise ValueError("Batch Cook requires Recipe / Materials.")

    drivers = [m for m in materials if (_val(m, "material_role") or "") == "Main Driver"]
    if len(drivers) != 1:
        raise ValueError("Main Material Output requires exactly one Main Driver material.")
    driver = drivers[0]

    pct = flt(_val(dish, "expected_increase_percent"))
    computed = []
    for m in materials:
        mq = flt(_val(m, "qty"))
        muom = _val(m, "uom")
        for_qty = flt(_val(m, "for_qty")) or 1.0
        if not math.isfinite(mq) or mq <= 0 or not muom or not math.isfinite(for_qty) or for_qty <= 0:
            raise ValueError(f"Recipe Material {_val(m, 'material_item') or ''}: positive Qty, UOM and For Qty are required.")
        base = ratio_qty(person_qty, mq, for_qty)
        effective, inc = apply_expected_increase(base, pct)
        computed.append((m, base, inc, effective, muom))

    driver_data = next(x for x in computed if x[0] is driver or (_val(driver, "name") and _val(x[0], "name") == _val(driver, "name")))
    driver_effective = driver_data[3]
    driver_per_output = flt(_val(driver, "qty_per_output"))
    output_uom = _val(dish, "output_uom")
    full_units = int(flt(_val(dish, "output_full_units_only") if _val(dish, "output_full_units_only") is not None else 1))

    warnings = []
    output_qty = None
    if output_uom and driver_per_output > 0:
        raw_output = driver_effective / driver_per_output
        output_qty = float(math.ceil(raw_output - EPS)) if full_units and raw_output > 0 else raw_output
    else:
        warnings.append("Output cannot be calculated yet. Set Output UOM and Main Driver Qty / Output UOM.")

    capacity = flt(_val(dish, "_resolved_capacity_qty"))
    load_uom = _val(dish, "_resolved_capacity_uom")
    runs = None
    total_load = None
    if output_qty is not None and capacity > 0:
        if load_uom == output_uom:
            total_load = output_qty
        else:
            total_load = 0.0
            for m, _, _, effective, muom in computed:
                per_output = flt(_val(m, "qty_per_output"))
                qty = effective
                if per_output > 0:
                    qty = output_qty * per_output
                elif driver_effective > 0 and (_val(m, "material_role") or "Dependent") == "Dependent" and _val(m, "operation_qty_mode") == "Recipe Ratio":
                    qty = effective * (output_qty * driver_per_output / driver_effective)
                total_load += _verified_recipe_load(m, qty, muom, load_uom)
        runs = max(1, int(math.ceil(total_load / capacity - EPS))) if total_load > 0 else 0

    result = {
        "dish": _val(dish, "name") or _val(dish, "dish_name"),
        "dish_name": _val(dish, "dish_name"),
        "dish_flow": "Produced Dish",
        "production_mode": "Batch Cook",
        "recipe_method": "Main Material Output",
        "profile": None,
        "person_qty": person_qty,
        "rows": [],
        "runs": runs,
        "run_basis": ("Output Units / Run" if load_uom == output_uom else "Recipe Total Load") if runs is not None else None,
        "recipe_total_load": total_load,
        "capacity_qty": capacity,
        "capacity_uom": load_uom,
        "output_qty": output_qty,
        "output_uom": output_uom,
        "output_basis": "Main Material Qty / Output" if output_qty is not None else None,
        "warnings": warnings,
    }

    for m, base, inc, effective, muom in computed:
        qty_per_output = flt(_val(m, "qty_per_output"))
        production_qty = effective
        if output_qty is not None and qty_per_output > 0:
            production_qty = output_qty * qty_per_output
        elif (
            output_qty is not None
            and driver_effective > 0
            and (_val(m, "material_role") or "Dependent") == "Dependent"
            and _val(m, "operation_qty_mode") == "Recipe Ratio"
        ):
            # Preserve the recipe ratio after rounding the main driver output.
            production_qty = effective * (output_qty * driver_per_output / driver_effective)

        purchase, issue = _material_packaging(m, production_qty, muom)
        purchase_required = int(flt(_val(m, "include_in_purchase") if _val(m, "include_in_purchase") is not None else 1))
        issue_required = int(flt(_val(m, "include_in_warehouse_issue") if _val(m, "include_in_warehouse_issue") is not None else 1))
        purchase_rule = "No" if not purchase_required else f"{_val(m, 'purchase_uom') or muom} · {_val(m, 'purchase_rounding') or 'Exact'}"
        issue_rule = "No" if not issue_required else f"{_val(m, 'issue_uom') or muom} · {_val(m, 'issue_rounding') or 'Exact'}"
        batch_display = f"{qty_per_output:g} {muom}" if qty_per_output > 0 else "—"

        result["rows"].append(_row(
            "Ingredient", dish,
            item_code=_val(m, "material_item"), item_name=_val(m, "material_name") or _val(m, "material_item"),
            item_name_arabic=_val(m, "material_name_arabic"),
            material_role=_val(m, "material_role") or "Dependent", calculation_basis="Per Person",
            base_demand_qty=base, increase_qty=inc, effective_demand_qty=effective, demand_uom=muom,
            production_qty=production_qty, production_uom=muom,
            purchase_qty=purchase.get("qty"), purchase_uom=purchase.get("uom"), purchase_display=purchase.get("display") or "—",
            issue_qty=issue.get("qty"), issue_uom=issue.get("uom"), issue_display=issue.get("display") or "—",
            purchase_required=purchase_required, purchase_rule=purchase_rule,
            issue_required=issue_required, issue_rule=issue_rule,
            rounding_difference_qty=issue.get("difference_qty"), rounding_difference_uom=muom,
            batch_size=(qty_per_output if qty_per_output > 0 else None),
            batch_uom=(muom if qty_per_output > 0 else None), batch_display=batch_display,
            runs=runs,
            temperature_c=flt(_val(dish, "default_temperature")),
            cooking_time_minutes=flt(_val(dish, "default_duration_minutes")),
            workstation=_val(dish, "default_workstation"),
            output_qty=output_qty, output_uom=output_uom, output_basis=result["output_basis"],
            output_person_capacity=(driver_per_output / (flt(_val(driver, "qty")) / (flt(_val(driver, "for_qty")) or 1.0)) if driver_per_output > 0 and flt(_val(driver, "qty")) > 0 else 0),
            output_approx_weight_qty=flt(_val(dish, "output_approx_weight_qty")),
            output_approx_weight_uom=_val(dish, "output_approx_weight_uom"),
            note=_val(m, "notes") or "Per Person demand; production aligned to explicit output quantities or dependent recipe ratio.",
        ))

    _attach_cycle_details(result, _capacity_loads(total_load or 0, capacity, runs), capacity, load_uom, flt(_val(dish, "default_duration_minutes")))
    return result


def _calculate_partial_batch_dish(dish, person_qty):
    """Allocate actual per-person recipe quantities into capacity-safe cycles.

    Whole packages are rounded before load calculation. Output uses the approved
    input-load equivalent per output unit, never an assumed cooked weight.
    """
    materials = list(_val(dish, "materials", []) or [])
    if not materials:
        raise ValueError("Batch Cook requires Recipe / Materials.")

    drivers = [m for m in materials if (_val(m, "material_role") or "") == "Main Driver"]
    if len(drivers) != 1:
        raise ValueError("Batch Cook requires exactly one Main Driver material in Recipe / Materials.")

    pct = flt(_val(dish, "expected_increase_percent"))
    if not math.isfinite(pct) or pct < 0:
        raise ValueError("Expected Increase must be finite and non-negative.")
    computed = []
    for m in materials:
        mq = flt(_val(m, "qty"))
        muom = _val(m, "uom")
        for_qty = flt(_val(m, "for_qty")) or 1.0
        if not math.isfinite(mq) or mq <= 0 or not muom or not math.isfinite(for_qty) or for_qty <= 0:
            raise ValueError(f"Recipe Material {_val(m, 'material_item') or ''}: positive Qty, UOM and For Qty are required.")
        base = ratio_qty(person_qty, mq, for_qty)
        effective, inc = apply_expected_increase(base, pct)
        computed.append((m, base, inc, effective, muom))

    load_uom = _val(dish, "_resolved_capacity_uom")
    load_per_run = flt(_val(dish, "_resolved_capacity_qty"))
    if not load_uom or not math.isfinite(load_per_run) or load_per_run <= 0:
        raise ValueError("Total Recipe Load requires a positive capacity and explicit load UOM.")
    if flt(_val(dish, "output_container_capacity_qty")) > 0 and _val(dish, "output_container_capacity_uom") != load_uom:
        raise ValueError("Total Recipe Load: output capacity UOM must match load UOM.")

    rates, factors, whole = [], [], []
    for material, _, _, _, muom in computed:
        rates.append(ratio_qty(1, _val(material, "qty"), _val(material, "for_qty")) * (1 + pct / 100))
        factors.append(_verified_recipe_load(material, 1, muom, load_uom))
        whole.append(muom.lower() == "pouch" or bool(frappe.db.get_value("UOM", muom, "must_be_whole_number")))
    per_person_load = math.fsum(rate * factor for rate, factor in zip(rates, factors))
    if not math.isfinite(per_person_load) or per_person_load <= 0 or any(rate <= 0 for rate in rates):
        raise ValueError("Recipe load per person must be positive and finite.")

    def amounts(persons):
        return [round_qty(rate * persons, "Round Up") if is_whole else rate * persons
                for rate, is_whole in zip(rates, whole)]

    def load_for(quantities):
        return math.fsum(qty * factor for qty, factor in zip(quantities, factors))

    # Whole-package rounding is included before deciding whether a batch fits.
    # Binary search finds the largest whole person count fitting this dish.
    lo, hi = 0, int(math.floor(load_per_run / per_person_load + EPS))
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if load_for(amounts(mid)) <= load_per_run + EPS:
            lo = mid
        else:
            hi = mid - 1
    persons_per_run = lo
    if not persons_per_run:
        raise ValueError("One person's recipe exceeds the configured workstation capacity.")
    runs = int(math.ceil(person_qty / persons_per_run - EPS)) if person_qty > 0 else 0
    cycle_persons = [min(persons_per_run, max(0, person_qty - i * persons_per_run)) for i in range(runs)]
    cycle_amounts = [amounts(persons) for persons in cycle_persons]
    loads = [load_for(qty) for qty in cycle_amounts]
    if any(load > load_per_run + EPS for load in loads):
        raise ValueError("Recipe cycle exceeds configured workstation capacity.")
    material_cycles = [[qty[i] for qty in cycle_amounts] for i in range(len(computed))]
    total_load = math.fsum(loads)

    output_uom = _val(dish, "output_uom")
    load_per_output = flt(_val(dish, "output_container_capacity_qty"))
    output_qty = None
    output_basis = None
    output_per_full_run = None
    if output_uom and load_per_output > 0:
        raw_output = total_load / load_per_output
        raw_full_output = load_for(amounts(persons_per_run)) / load_per_output
        if int(flt(_val(dish, "output_full_units_only") if _val(dish, "output_full_units_only") is not None else 1)):
            output_qty = float(math.ceil(raw_output - EPS))
            output_per_full_run = float(math.ceil(raw_full_output - EPS))
        else:
            output_qty = raw_output
            output_per_full_run = raw_full_output
        output_basis = "Recipe Total Load"

    warnings = []
    if runs is None:
        warnings.append("Runs cannot be calculated yet. Enter Recipe Load / Run for the Kettle.")
    if output_qty is None:
        warnings.append("Output cannot be calculated yet. Enter Output UOM and Recipe Load / Output UOM.")

    result = {
        "dish": _val(dish, "name") or _val(dish, "dish_name"),
        "dish_name": _val(dish, "dish_name"),
        "dish_flow": "Produced Dish",
        "production_mode": "Batch Cook",
        "recipe_method": "Total Recipe Load",
        "profile": None,
        "person_qty": person_qty,
        "rows": [],
        "runs": runs,
        "run_basis": "Recipe Total Load" if runs is not None else None,
        "recipe_total_load": total_load,
        "persons_per_run": persons_per_run,
        "output_per_full_run": output_per_full_run,
        "cycle_persons": cycle_persons,
        "load_per_person": per_person_load,
        "recipe_load_per_run": load_per_run or None,
        "recipe_load_per_output": load_per_output or None,
        "output_qty": output_qty,
        "output_uom": output_uom,
        "output_basis": output_basis,
        "warnings": warnings,
    }

    for idx, (m, base, inc, effective, muom) in enumerate(computed):
        actual = math.fsum(material_cycles[idx])
        purchase, issue = _material_operational_packaging(m, actual, muom)
        # A configured commercial rounding may not reduce executable requirements.
        if purchase.get("uom") and purchase.get("base_equivalent", 0) + EPS < actual:
            warnings.append(f"{_val(m, 'material_item')}: purchase rounding increased to cover actual production.")
            purchase = package_result(actual, muom, _val(m, "purchase_uom") or muom,
                                      _val(m, "purchase_pack_qty"), _val(m, "purchase_pack_content_uom"), "Round Up")
        if uses_purchase_for_issue(m, material=True):
            issue = purchase.copy()
        elif issue.get("uom") and issue.get("complete") and issue.get("base_equivalent", 0) + EPS < actual:
            warnings.append(f"{_val(m, 'material_item')}: issue rounding increased to cover actual production.")
            issue = _issue_pack_result(actual, muom, _val(m, "issue_uom") or muom,
                                     _val(m, "issue_conversion_qty"), _val(m, "issue_conversion_uom"), "Round Up")
        # Show exact whole baskets + remaining individual Pouches; stock stays Pouch.
        # Keep commercial package rounding separate from executable batch quantities.
        issue_unit = _val(m, "issue_uom")
        issue_factor = flt(_val(m, "issue_conversion_qty")) if issue_unit == "Basket" else flt(_val(m, "_display_basket_qty"))
        def batch_display(qty):
            return _pouch_basket_display(qty, muom, issue_factor)
        if issue.get("uom") == muom and muom.lower() == "pouch":
            issue["display"] = batch_display(issue["qty"])
        batch_qty = material_cycles[idx][0] if runs else amounts(persons_per_run)[idx]
        batch_pkg = {"qty": batch_qty, "uom": muom, "display": batch_display(batch_qty)}
        # Store all actual cycle quantities in the existing plan/print note.
        cycle_note = " | ".join(filter(None, [_val(m, "notes"), "First/full run: " + batch_pkg["display"],
            ("Last run: " + batch_display(material_cycles[idx][-1])) if runs > 1 else "",
            f"Persons / full run: {persons_per_run}"]))
        if _val(m, "material_role") == "Main Driver" and output_per_full_run is not None:
            cycle_note += f" | Estimated output / full run: {output_per_full_run:g} {output_uom} (total output calculated across all runs)"
        purchase_required = int(flt(_val(m, "include_in_purchase") if _val(m, "include_in_purchase") is not None else 1))
        issue_required = int(flt(_val(m, "include_in_warehouse_issue") if _val(m, "include_in_warehouse_issue") is not None else 1))
        purchase_rule = "No"
        if purchase_required:
            purchase_rule = f"{_val(m, 'purchase_uom') or muom} · {_val(m, 'purchase_rounding') or 'Nearest Whole'}"
        issue_rule = "No"
        if issue_required:
            issue_rule = f"{_val(m, 'issue_uom') or muom} · {_val(m, 'issue_rounding') or 'Nearest Whole'}"

        result["rows"].append(_row(
            "Ingredient", dish,
            item_code=_val(m, "material_item"), item_name=_val(m, "material_name") or _val(m, "material_item"),
            item_name_arabic=_val(m, "material_name_arabic"),
            material_role=_val(m, "material_role") or "Dependent", calculation_basis="Per Person",
            base_demand_qty=base, increase_qty=inc, effective_demand_qty=effective, demand_uom=muom,
            production_qty=actual, production_uom=muom,
            purchase_qty=purchase.get("qty"), purchase_uom=purchase.get("uom"), purchase_display=purchase.get("display") or "—",
            issue_qty=issue.get("qty"), issue_uom=issue.get("uom"), issue_display=issue.get("display") or "—",
            purchase_required=purchase_required, purchase_rule=purchase_rule,
            issue_required=issue_required, issue_rule=issue_rule,
            rounding_difference_qty=issue.get("difference_qty"), rounding_difference_uom=muom,
            batch_size=(batch_pkg.get("qty") if batch_pkg else None),
            batch_uom=(batch_pkg.get("uom") if batch_pkg else None),
            batch_display=(batch_pkg.get("display") if batch_pkg else "—"),
            runs=runs,
            temperature_c=flt(_val(dish, "default_temperature")),
            cooking_time_minutes=flt(_val(dish, "default_duration_minutes")),
            workstation=_val(dish, "default_workstation"),
            output_qty=output_qty, output_uom=output_uom, output_basis=output_basis,
            output_person_capacity=flt(_val(dish, "output_person_capacity")),
            output_approx_weight_qty=flt(_val(dish, "output_approx_weight_qty")),
            output_approx_weight_uom=_val(dish, "output_approx_weight_uom"),
            note=cycle_note,
        ))

    _attach_cycle_details(result, loads, load_per_run, load_uom, flt(_val(dish, "default_duration_minutes")), material_cycles)
    return result


def validate_inline_full_batch_capacity(dish):
    from taj_core.catering.doctype.catering_workstation.catering_workstation import get_dish_capacity
    capacity, load_uom = get_dish_capacity(dish)
    driver = _inline_main_driver(dish)
    driver_qty = _inline_driver_batch_capacity(driver)
    driver_uom = _val(driver, "uom")
    if driver_qty <= 0:
        driver_qty = flt(_val(driver, "full_batch_qty"))
        driver_uom = _val(driver, "full_batch_uom")
    if not math.isfinite(driver_qty) or driver_qty <= 0:
        raise ValueError("Full Batch requires a positive driver batch quantity.")
    load = _verified_recipe_load(driver, driver_qty, driver_uom, load_uom)
    for material in _val(dish, "materials", []) or []:
        if material is driver or (_val(driver, "name") and _val(material, "name") == _val(driver, "name")):
            continue
        qty = flt(_val(material, "qty"))
        if not math.isfinite(qty) or qty <= 0:
            raise ValueError("Full Batch requires positive material quantities.")
        load += _verified_recipe_load(material, qty, _val(material, "uom"), load_uom)
    if not math.isfinite(load) or load > capacity + EPS:
        raise ValueError(f"Full Batch load {load:g} {load_uom} exceeds workstation capacity {capacity:g} {load_uom}.")
    return load, capacity, load_uom


def _calculate_inline_batch_dish(dish, person_qty):
    """Calculate a Batch Cook dish whose raw-material recipe lives on Catering Dish.

    Run-sizing priority:
    1. Main Driver Batch-UOM conversion when known.
    2. Approx. Persons / Full Batch for variable packs.
    3. Exact Output / Full Batch x Approx. Persons / Output.
    4. Otherwise keep Runs and all run-dependent quantities unknown (None).

    This is important for recipes such as Chicken Rendang where the kitchen knows
    "11 Carton / Kettle" but the number of chicken pieces per Carton varies.
    """
    driver = _inline_main_driver(dish)
    sq = flt(_val(driver, "qty"))
    sfq = flt(_val(driver, "for_qty")) or 1
    su = _val(driver, "uom")
    sfu = _val(driver, "for_uom") or "Person"
    if sq <= 0 or not su:
        raise ValueError("Main Driver requires Qty and UOM.")
    if sfu != "Person":
        raise ValueError("Main Driver serving denominator must be Person.")

    base = ratio_qty(person_qty, sq, sfq)
    effective, inc = apply_expected_increase(base, _val(dish, "expected_increase_percent"))
    cap = _inline_driver_batch_capacity(driver)
    full = _recipe_method(dish) == "Full Batch"
    if full:
        full_load, full_capacity, full_uom = validate_inline_full_batch_capacity(dish)
    exact_output_qty_per_batch = flt(_val(dish, "batch_output_qty_per_batch"))
    output_person_capacity = flt(_val(dish, "output_person_capacity"))
    batch_person_capacity = flt(_val(dish, "batch_person_capacity"))
    warnings = []

    driver_prod = None
    driver_prod_uom = su
    batch_factor = None
    runs = None
    using_batch_uom = False
    run_basis = None

    if cap > 0:
        raw_batches = effective / cap
        runs = math.ceil(raw_batches - EPS) if full and raw_batches > 0 else raw_batches
        batch_factor = float(runs) if full else raw_batches
        driver_prod = cap * batch_factor
        run_basis = "Main Driver Batch Conversion"
    elif batch_person_capacity > 0:
        pct = flt(_val(dish, "expected_increase_percent"))
        effective_person_qty = flt(person_qty) * (1.0 + pct / 100.0)
        raw_batches = effective_person_qty / batch_person_capacity
        runs = math.ceil(raw_batches - EPS) if full and raw_batches > 0 else raw_batches
        batch_factor = float(runs) if full else raw_batches
        driver_prod = flt(_val(driver, "full_batch_qty")) * batch_factor
        driver_prod_uom = _val(driver, "full_batch_uom")
        using_batch_uom = True
        run_basis = "Approx. Persons / Full Batch"
        warnings.append(
            "Main Driver pack content is variable; Runs are calculated from Approx. Persons / Full Batch."
        )
    else:
        persons_per_batch = exact_output_qty_per_batch * output_person_capacity
        if persons_per_batch > 0:
            pct = flt(_val(dish, "expected_increase_percent"))
            effective_person_qty = flt(person_qty) * (1.0 + pct / 100.0)
            raw_batches = effective_person_qty / persons_per_batch
            runs = math.ceil(raw_batches - EPS) if full and raw_batches > 0 else raw_batches
            batch_factor = float(runs) if full else raw_batches
            driver_prod = flt(_val(driver, "full_batch_qty")) * batch_factor
            driver_prod_uom = _val(driver, "full_batch_uom")
            using_batch_uom = True
            run_basis = "Cooked Output Capacity"
            warnings.append(
                "Main Driver pack content is variable; Runs are calculated from cooked output capacity."
            )
        else:
            warnings.append(
                "Runs cannot be calculated yet. Enter Base Qty / Batch UOM, or Approx. Persons / Full Batch, or Exact Output Qty / Full Batch plus Approx. Persons / Output UOM."
            )

    if batch_factor is not None:
        output = _batch_output_plan(
            dish, (driver_prod if not using_batch_uom else 0.0), sq, sfq, batch_factor,
            exact_qty_per_batch=exact_output_qty_per_batch,
            exact_output_uom=_val(dish, "output_uom") or _val(dish, "batch_output_uom"),
        )

        # When runs are sized without a piece/carton conversion, preserve the known
        # person capacity of the full batches so output can still be estimated.
        produced_person_equivalent = 0.0
        if using_batch_uom:
            if batch_person_capacity > 0:
                produced_person_equivalent = batch_factor * batch_person_capacity
            elif exact_output_qty_per_batch > 0 and output_person_capacity > 0:
                produced_person_equivalent = batch_factor * exact_output_qty_per_batch * output_person_capacity

            if produced_person_equivalent > 0:
                output["produced_person_equivalent"] = produced_person_equivalent
                if not output.get("basis") and _val(dish, "output_uom") and output_person_capacity > 0:
                    raw_output = produced_person_equivalent / output_person_capacity
                    full_units = int(flt(_val(dish, "output_full_units_only") if _val(dish, "output_full_units_only") is not None else 1))
                    output["qty"] = float(math.ceil(raw_output - EPS)) if full_units and raw_output > 0 else raw_output
                    output["uom"] = _val(dish, "output_uom")
                    output["basis"] = "Approx Person Capacity"

        # A configured Output UOM alone does not mean the calculated quantity is zero.
        # Without an exact yield or person-capacity basis, the output is still unknown.
        if not output.get("basis"):
            output["qty"] = None
            output["approx_total_weight_qty"] = None
    else:
        output = {
            "qty": None,
            "uom": _val(dish, "output_uom") or _val(dish, "batch_output_uom"),
            "basis": None,
            "produced_person_equivalent": None,
            "person_capacity": output_person_capacity,
            "approx_weight_qty": flt(_val(dish, "output_approx_weight_qty")),
            "approx_weight_uom": _val(dish, "output_approx_weight_uom"),
            "approx_total_weight_qty": None,
        }

    result = {
        "dish": _val(dish, "name") or _val(dish, "dish_name"),
        "dish_name": _val(dish, "dish_name"),
        "dish_flow": "Produced Dish",
        "production_mode": "Batch Cook",
        "recipe_method": "Full Batch",
        "profile": None,
        "person_qty": person_qty,
        "rows": [],
        "runs": (int(math.ceil(runs - EPS)) if runs is not None else None),
        "run_basis": run_basis,
        "batch_person_capacity": batch_person_capacity or None,
        "output_qty": output["qty"],
        "output_uom": output["uom"],
        "output_basis": output["basis"],
        "warnings": warnings,
    }

    if driver_prod is None:
        purchase, issue = _none_package(), _none_package()
    elif using_batch_uom:
        purchase, issue = _batch_unit_packaging(driver, driver_prod, driver_prod_uom)
    else:
        purchase, issue = _material_packaging(driver, driver_prod, su)

    result["rows"].append(_row(
        "Ingredient", dish,
        item_code=_val(driver, "material_item"), item_name=_val(driver, "material_name") or _val(driver, "material_item"),
        material_role="Main Driver", calculation_basis="Per Person",
        base_demand_qty=base, increase_qty=inc, effective_demand_qty=effective, demand_uom=su,
        production_qty=driver_prod, production_uom=driver_prod_uom,
        purchase_qty=(purchase["qty"] if driver_prod is not None else None), purchase_uom=purchase["uom"], purchase_display=(purchase["display"] if driver_prod is not None else "—"),
        issue_qty=(issue["qty"] if driver_prod is not None else None), issue_uom=issue["uom"], issue_display=(issue["display"] if driver_prod is not None else "—"),
        purchase_required=int(flt(_val(driver, "include_in_purchase") if _val(driver, "include_in_purchase") is not None else 1)),
        purchase_rule=_packaging_rule(int(flt(_val(driver, "include_in_purchase") if _val(driver, "include_in_purchase") is not None else 1)), _val(driver, "purchase_uom"), driver_prod_uom if using_batch_uom else su, _val(driver, "purchase_rounding")),
        issue_required=int(flt(_val(driver, "include_in_warehouse_issue") if _val(driver, "include_in_warehouse_issue") is not None else 1)),
        issue_rule=_packaging_rule(int(flt(_val(driver, "include_in_warehouse_issue") if _val(driver, "include_in_warehouse_issue") is not None else 1)), _val(driver, "issue_uom"), driver_prod_uom if using_batch_uom else su, _val(driver, "issue_rounding")),
        rounding_difference_qty=(issue["difference_qty"] if driver_prod is not None else None), rounding_difference_uom=(driver_prod_uom if using_batch_uom else su),
        batch_size=flt(_val(driver, "full_batch_qty")), batch_uom=_val(driver, "full_batch_uom"), runs=result["runs"],
        temperature_c=flt(_val(dish, "default_temperature")),
        cooking_time_minutes=flt(_val(dish, "default_duration_minutes")),
        workstation=_val(dish, "default_workstation"),
        output_qty=output["qty"], output_uom=output["uom"], output_basis=output["basis"],
        output_person_capacity=output["person_capacity"],
        output_approx_weight_qty=output["approx_weight_qty"], output_approx_weight_uom=output["approx_weight_uom"],
        output_approx_total_weight_qty=output["approx_total_weight_qty"],
        produced_person_equivalent=output["produced_person_equivalent"],
        note=(
            f"Main Driver. Batch Policy: {_val(dish, 'batch_policy') or 'Full Batch Only'}"
            + (f" | Run basis: {run_basis}" if run_basis else " | Run planning data pending.")
            + (f" | Output basis: {output['basis']}" if output["basis"] else " | Output planning data pending.")
        ),
    ))

    for m in _val(dish, "materials", []) or []:
        if m is driver or (_val(driver, "name") and _val(m, "name") == _val(driver, "name")):
            continue
        basis = _val(m, "calculation_basis") or "Per Full Batch"
        mq = flt(_val(m, "qty"))
        muom = _val(m, "uom")
        for_qty = flt(_val(m, "for_qty")) or 1

        base_demand = None
        increase_qty = None
        effective_demand = None

        if basis == "Per Full Batch":
            qty = (mq * batch_factor) if batch_factor is not None else None
        elif basis == "Per Main Material":
            if using_batch_uom or cap <= 0 or driver_prod is None:
                qty = None
                if batch_factor is not None:
                    warnings.append(f"{_val(m, 'material_item') or 'Dependent material'}: Per Main Material needs the Main Driver Batch-UOM conversion.")
            else:
                qty = ratio_qty(driver_prod, mq, for_qty)
        elif basis == "Per Person":
            base_demand = ratio_qty(person_qty, mq, for_qty)
            effective_demand, increase_qty = apply_expected_increase(base_demand, _val(dish, "expected_increase_percent"))
            qty = effective_demand
        elif basis == "Per Output":
            qty = ratio_qty(output["qty"], mq, for_qty) if output.get("qty") is not None else None
        else:
            qty = (mq * batch_factor) if batch_factor is not None else None

        if qty is None:
            purchase_m, issue_m = _none_package(), _none_package()
        else:
            purchase_m, issue_m = _material_packaging(m, qty, muom)

        result["rows"].append(_row(
            "Ingredient", dish,
            item_code=_val(m, "material_item"), item_name=_val(m, "material_name") or _val(m, "material_item"),
            material_role=_val(m, "material_role") or "Dependent", calculation_basis=basis,
            base_demand_qty=base_demand, increase_qty=increase_qty, effective_demand_qty=effective_demand, demand_uom=(muom if base_demand is not None else None),
            production_qty=qty, production_uom=muom,
            purchase_qty=(purchase_m["qty"] if qty is not None else None), purchase_uom=purchase_m["uom"], purchase_display=(purchase_m["display"] if qty is not None else "—"),
            issue_qty=(issue_m["qty"] if qty is not None else None), issue_uom=issue_m["uom"], issue_display=(issue_m["display"] if qty is not None else "—"),
            purchase_required=int(flt(_val(m, "include_in_purchase") if _val(m, "include_in_purchase") is not None else 1)),
            purchase_rule=_packaging_rule(int(flt(_val(m, "include_in_purchase") if _val(m, "include_in_purchase") is not None else 1)), _val(m, "purchase_uom"), muom, _val(m, "purchase_rounding")),
            issue_required=int(flt(_val(m, "include_in_warehouse_issue") if _val(m, "include_in_warehouse_issue") is not None else 1)),
            issue_rule=_packaging_rule(int(flt(_val(m, "include_in_warehouse_issue") if _val(m, "include_in_warehouse_issue") is not None else 1)), _val(m, "issue_uom"), muom, _val(m, "issue_rounding")),
            rounding_difference_qty=(issue_m["difference_qty"] if qty is not None else None), rounding_difference_uom=muom,
            batch_size=(mq if basis == "Per Full Batch" else 0), batch_uom=(muom if basis == "Per Full Batch" else None),
            runs=(result["runs"] if basis == "Per Full Batch" else None),
            note=_val(m, "notes") or basis,
        ))
    if full and result["runs"] is not None:
        _attach_cycle_details(result, [full_load] * result["runs"], full_capacity, full_uom, flt(_val(dish, "default_duration_minutes")))
    return result

def validate_profile_capacity(profile):
    from taj_core.catering.doctype.catering_workstation.catering_workstation import get_capacity
    from taj_core.catering.services.purchase_requirements import item_uom_ratio
    capacity, uom = get_capacity(profile.workstation)
    def load(item_code, qty, source_uom):
        if not math.isfinite(qty) or qty <= 0:
            raise ValueError("Profile batch material quantity must be positive and finite.")
        if source_uom == uom:
            return qty
        item = frappe.get_doc("Item", item_code)
        item.check_permission("read")
        ratio = float(item_uom_ratio(item, source_uom, uom))
        if not math.isfinite(ratio) or ratio <= 0:
            raise ValueError("Invalid profile load conversion.")
        return qty / ratio
    total = load(profile.driver_item, _driver_batch_capacity(profile), profile.driver_serving_uom)
    for row in profile.materials or []:
        total += load(row.material_item, flt(row.qty_per_batch), row.uom)
    if not math.isfinite(total) or total > capacity + EPS:
        raise ValueError(f"Profile batch load {total:g} {uom} exceeds workstation capacity {capacity:g} {uom}.")
    return total, capacity, uom


def _calculate_batch_dish(dish, person_qty, profile_name):
    # Defensive fallback for legacy/direct callers. A Production Profile is optional
    # for Batch Cook in v5.4+: when no profile is selected, calculate from the
    # Main Driver + dependent materials stored directly on Catering Dish.
    if not profile_name:
        return _calculate_inline_batch_dish(dish, person_qty)
    profile = frappe.get_doc("Catering Production Profile", profile_name)
    profile.check_permission("read")
    if not profile.is_active:
        raise ValueError("Production Profile must be active")
    if profile.dish and profile.dish != _val(dish, "name"):
        raise ValueError("Production Profile belongs to another dish")
    profile.refresh_item_uoms()
    full_load, equipment_capacity, equipment_uom = validate_profile_capacity(profile)
    sq = flt(profile.driver_serving_qty)
    sfq = flt(profile.driver_serving_for_qty) or 1
    su = profile.driver_serving_uom
    base = ratio_qty(person_qty, sq, sfq)
    effective, inc = apply_expected_increase(base, _val(dish, "expected_increase_percent"))
    cap = _driver_batch_capacity(profile)
    raw_batches = effective / cap if cap else 0
    full = profile.batch_policy == "Full Batch Only"
    runs = math.ceil(raw_batches - EPS) if full and raw_batches > 0 else raw_batches
    batch_factor = float(runs) if full else raw_batches
    driver_prod = cap * batch_factor

    exact_output_qty_per_batch = flt(profile.output_qty_per_batch)
    exact_output_uom = profile.output_uom if exact_output_qty_per_batch > 0 and profile.output_uom else _val(dish, "output_uom")
    output = _batch_output_plan(
        dish, driver_prod, sq, sfq, batch_factor,
        exact_qty_per_batch=exact_output_qty_per_batch,
        exact_output_uom=exact_output_uom,
    )

    result = {
        "dish": _val(dish, "name") or _val(dish, "dish_name"), "dish_name": _val(dish, "dish_name"),
        "dish_flow": "Produced Dish", "production_mode": "Batch Cook", "profile": profile.name,
        "person_qty": person_qty, "rows": [], "runs": int(math.ceil(runs - EPS)) if runs else 0,
        "output_qty": output["qty"], "output_uom": output["uom"], "output_basis": output["basis"],
    }

    purchase = package_result(driver_prod, su, profile.driver_purchase_uom, profile.driver_purchase_content_qty, profile.driver_purchase_content_uom, profile.driver_purchase_rounding or "Exact")
    issue = _issue_pack_result(driver_prod, su, profile.driver_issue_uom, profile.driver_issue_content_qty, profile.driver_issue_content_uom, profile.driver_issue_rounding or "Exact")
    result["rows"].append(_row(
        "Ingredient", dish, item_code=profile.driver_item, item_name=profile.driver_item,
        material_role="Main Driver", purchase_required=1, issue_required=1,
        purchase_rule_snapshot=frappe.as_json({"required": 1, "purchase_uom": profile.driver_purchase_uom or su, "pack_qty": flt(profile.driver_purchase_content_qty), "content_uom": profile.driver_purchase_content_uom, "rounding": profile.driver_purchase_rounding or "Exact"}),
        base_demand_qty=base, increase_qty=inc, effective_demand_qty=effective, demand_uom=su,
        production_qty=driver_prod, production_uom=su,
        purchase_qty=purchase["qty"], purchase_uom=purchase["uom"], purchase_display=purchase["display"],
        issue_qty=issue["qty"], issue_uom=issue["uom"], issue_display=issue["display"],
        rounding_difference_qty=issue["difference_qty"], rounding_difference_uom=su,
        batch_size=flt(profile.driver_batch_qty), batch_uom=profile.driver_batch_uom, runs=result["runs"],
        temperature_c=flt(profile.temperature), cooking_time_minutes=flt(profile.duration_minutes), workstation=profile.workstation,
        output_qty=output["qty"], output_uom=output["uom"], output_basis=output["basis"],
        output_person_capacity=output["person_capacity"],
        output_approx_weight_qty=output["approx_weight_qty"], output_approx_weight_uom=output["approx_weight_uom"],
        output_approx_total_weight_qty=output["approx_total_weight_qty"],
        produced_person_equivalent=output["produced_person_equivalent"],
        note=(
            f"Driver. Batch Policy: {profile.batch_policy}"
            + (f" | Output basis: {output['basis']}" if output["basis"] else " | Output planning data pending.")
        ),
    ))

    for m in profile.materials or []:
        qty = flt(m.qty_per_batch) * batch_factor
        uom = m.uom
        purchase, issue = _material_packaging(m, qty, uom, prefix="profile")
        result["rows"].append(_row(
            "Ingredient", dish, item_code=m.material_item, item_name=m.material_item,
            purchase_required=int(flt(m.include_in_purchase)), issue_required=int(flt(m.include_in_issue)),
            purchase_rule_snapshot=frappe.as_json({"required": int(flt(m.include_in_purchase)), "purchase_uom": m.purchase_uom or uom, "pack_qty": flt(m.purchase_content_qty), "content_uom": m.purchase_content_uom, "rounding": m.purchase_rounding or "Exact"}),
            production_qty=qty, production_uom=uom,
            purchase_qty=purchase["qty"], purchase_uom=purchase["uom"], purchase_display=purchase["display"],
            issue_qty=issue["qty"], issue_uom=issue["uom"], issue_display=issue["display"],
            rounding_difference_qty=issue["difference_qty"], rounding_difference_uom=uom,
            batch_size=flt(m.qty_per_batch), batch_uom=uom,
            note=m.notes or "",
        ))
    # Profile batch size is the approved recipe size, not the equipment maximum.
    loads = _capacity_loads(full_load * batch_factor, full_load, result["runs"])
    _attach_cycle_details(result, loads, equipment_capacity, equipment_uom, flt(profile.duration_minutes))
    return result


def calculate_menu_plan(menu_name, person_qty, service_period=None, meal_type=None, dish_demand_factors=None, service_location=None):
    from taj_core.catering.services.menu_validation import require_menu
    menu = frappe.get_doc("Catering Menu", menu_name)
    require_menu(menu)
    rows = []
    for _, calc in menu_calculations(menu, person_qty, service_period, meal_type, service_location,
                                     dish_demand_factors=dish_demand_factors):
        rows.extend(calc["rows"])
    return {"person_qty": person_qty, "rows": rows}


def menu_calculations(menu, person_qty, service_period, meal_type, service_location,
                      *, dish_demand_factors=None, only_dish=None):
    """Expand one validated service context for planning, adjustments and purchase preview."""
    dish_demand_factors = dish_demand_factors or {}
    for line in menu.get("dish_lines") or []:
        if service_period and line.service_period != service_period: continue
        if meal_type and line.meal_type != meal_type: continue
        target = _val(line, "service_location")
        if target:
            if not service_location:
                raise ValueError("Menu has location-specific lines; assign a service location before calculation.")
            if target != service_location:
                continue
        if not line.dish and not line.meal_package:
            raise ValueError("Unresolved historical menu line: " + str(line.get('notes') or line.name))
        sources = []
        if line.dish: sources.append((line.dish, line))
        elif line.meal_package:
            package = frappe.get_doc("Catering Meal Package", line.meal_package)
            package.check_permission("read")
            for pitem in package.get("items") or []:
                if pitem.dish: sources.append((pitem.dish, pitem))
        for dish_name, source in sources:
            if only_dish and dish_name != only_dish:
                continue
            dish = frappe.get_doc("Catering Dish", dish_name)
            dish.check_permission("read")
            if (dish.production_mode == "Heat / Reheat" and "[CAPACITY PENDING]" in (dish.cooking_instructions or "")
                    and (not dish.default_workstation
                         or not dish.handling_uom or flt(dish.handling_content_qty) <= 0)):
                raise ValueError(f"Reheat capacity pending: {dish_name}")
            demand_factor = flt(
                dish_demand_factors.get(dish_name, 1.0)
            )
            if demand_factor < 0:
                raise ValueError(
                    f"Dish demand factor cannot be negative: {dish_name}"
                )

            if dish.production_mode == "Batch Cook":
                calc = calculate_dish_doc(
                    dish,
                    person_qty=person_qty,
                    demand_factor=demand_factor,
                )
            else:
                serving = {
                    "serving_qty": _val(source, "serving_qty") or _val(dish, "serving_qty"),
                    "serving_uom": _val(source, "serving_uom") or _val(dish, "serving_uom"),
                    "serving_for_qty": _val(source, "serving_for_qty") or _val(dish, "serving_for_qty") or 1,
                    "serving_for_uom": _val(source, "serving_for_uom") or _val(dish, "serving_for_uom") or "Person",
                }
                calc = calculate_dish_doc(
                    dish,
                    person_qty=person_qty,
                    serving_override=serving,
                    demand_factor=demand_factor,
                )
            yield line, calc
