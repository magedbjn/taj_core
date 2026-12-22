import hashlib
import math
import json

import frappe

from frappe.utils import flt, today

from taj_core.catering.services.calculation_engine import (
    round_qty,
)


def _material_rule(
    plan,
    row,
):
    snapshot = row.get("purchase_rule_snapshot") if hasattr(row, "get") else None
    if snapshot:
        try:
            rule = json.loads(snapshot)
            if not isinstance(rule, dict) or not {"required", "purchase_uom", "pack_qty", "content_uom", "rounding"}.issubset(rule):
                raise ValueError("Incomplete purchase rule")
            if rule["required"] not in (0, 1):
                raise ValueError("Invalid purchase flag")
            if not math.isfinite(float(rule["pack_qty"])) or float(rule["pack_qty"]) < 0:
                raise ValueError("Invalid package quantity")
            return rule
        except (ValueError, TypeError):
            frappe.throw(f"Plan {plan.name}, row #{row.idx}: invalid purchase rule snapshot.")

    if not row.dish:
        frappe.throw(
            f"Plan {plan.name}, row #{row.idx}: "
            "Dish is required for purchase aggregation."
        )

    dish = frappe.get_doc(
        "Catering Dish",
        row.dish,
    )

    if row.row_kind == "Direct Item":
        return {
            "required":
                int(
                    flt(
                        dish.get(
                            "purchase_required"
                        )
                    )
                ),
            "purchase_uom":
                dish.get(
                    "purchase_uom"
                )
                or row.purchase_uom,
            "pack_qty":
                flt(
                    dish.get(
                        "purchase_pack_qty"
                    )
                ),
            "content_uom":
                dish.get(
                    "purchase_pack_content_uom"
                ),
            "rounding":
                dish.get(
                    "purchase_rounding"
                )
                or "Exact",
        }

    matches = []

    for material in (
        dish.get("materials")
        or []
    ):
        if (
            material.get(
                "material_item"
            )
            != row.item_code
        ):
            continue

        purchase_uom = (
            material.get(
                "purchase_uom"
            )
            or material.get("uom")
        )

        if (
            row.purchase_uom
            and purchase_uom
            and row.purchase_uom
            != purchase_uom
        ):
            continue

        matches.append(
            material
        )

    if len(matches) != 1:
        frappe.throw(
            f"Plan {plan.name}, Dish {row.dish}, "
            f"Item {row.item_code}: expected exactly "
            "one purchase material rule."
        )

    material = matches[0]

    return {
        "required":
            int(
                flt(
                    material.get(
                        "include_in_purchase"
                    )
                )
            ),
        "purchase_uom":
            material.get(
                "purchase_uom"
            )
            or material.get("uom")
            or row.purchase_uom,
        "pack_qty":
            flt(
                material.get(
                    "purchase_pack_qty"
                )
            ),
        "content_uom":
            material.get(
                "purchase_pack_content_uom"
            ),
        "rounding":
            material.get(
                "purchase_rounding"
            )
            or "Exact",
    }


def _base_requirement(row):
    production_qty = flt(
        row.production_qty
    )

    production_uom = (
        row.production_uom
        or None
    )

    if (
        production_qty > 0
        and production_uom
    ):
        return (
            production_qty,
            production_uom,
        )

    return (
        flt(
            row.effective_demand_qty
        ),
        row.demand_uom,
    )


def build_consolidated_requirement(
    plans,
):
    grouped = {}

    for plan in plans:
        for row in (
            plan.items or []
        ):
            if not row.item_code:
                continue

            rule = _material_rule(
                plan,
                row,
            )

            if not rule["required"]:
                continue

            required_qty, base_uom = (
                _base_requirement(
                    row
                )
            )

            if not math.isfinite(required_qty) or required_qty < 0:
                frappe.throw("Invalid consolidated requirement quantity.")
            if required_qty == 0:
                continue

            requested_uom = (
                row.purchase_uom
                or rule[
                    "purchase_uom"
                ]
                or base_uom
            )

            if not requested_uom:
                frappe.throw(
                    f"Plan {plan.name}, Item "
                    f"{row.item_code}: "
                    "Purchase UOM is missing."
                )

            pack_qty = flt(
                rule["pack_qty"]
            )

            if not math.isfinite(pack_qty) or pack_qty < 0:
                frappe.throw("Invalid purchase package quantity.")

            content_uom = (
                rule["content_uom"]
            )

            if requested_uom == base_uom:
                raw_purchase_qty = (
                    required_qty
                )

            elif (
                pack_qty > 0
                and content_uom
                == base_uom
            ):
                raw_purchase_qty = (
                    required_qty
                    / pack_qty
                )

            else:
                frappe.throw(
                    f"Plan {plan.name}, Item "
                    f"{row.item_code}: cannot safely "
                    "aggregate before rounding. "
                    f"Production is {base_uom}, "
                    f"Purchase is {requested_uom}."
                )

            if not math.isfinite(raw_purchase_qty):
                frappe.throw("Invalid raw purchase quantity.")

            item = frappe.get_doc(
                "Item",
                row.item_code,
            )

            item.check_permission("read")
            if item.get("disabled"):
                frappe.throw(f"Item {row.item_code} is disabled.")

            if not int(
                flt(
                    item.get(
                        "is_purchase_item"
                    )
                )
            ):
                frappe.throw(
                    f"Item {row.item_code} "
                    "is not enabled for Purchase."
                )

            (
                mr_uom,
                conversion_factor,
            ) = (
                plan._resolve_material_request_uom(
                    item,
                    requested_uom,
                    pack_qty,
                    content_uom,
                )
            )

            key = (
                row.item_code,
                mr_uom,
                round(
                    flt(
                        conversion_factor
                    ),
                    9,
                ),
            )

            rounding = (
                rule["rounding"]
                or "Exact"
            )

            current = grouped.get(
                key
            )

            if current:
                if (
                    current["rounding"]
                    != rounding
                ):
                    frappe.throw(
                        f"Item {row.item_code}: "
                        "selected plans use different "
                        "Purchase Rounding rules."
                    )

                current[
                    "raw_purchase_qty"
                ] += raw_purchase_qty

                current[
                    "plans"
                ].add(plan.name)

            else:
                grouped[key] = {
                    "item_code":
                        row.item_code,
                    "item_name":
                        item.get(
                            "item_name"
                        ),
                    "uom":
                        mr_uom,
                    "conversion_factor":
                        flt(
                            conversion_factor
                        ),
                    "stock_uom":
                        item.get(
                            "stock_uom"
                        ),
                    "rounding":
                        rounding,
                    "raw_purchase_qty":
                        raw_purchase_qty,
                    "plans":
                        {plan.name},
                }

    result = []

    for row in grouped.values():
        if not math.isfinite(row["raw_purchase_qty"]):
            frappe.throw("Invalid aggregated purchase quantity.")
        qty = round_qty(
            row[
                "raw_purchase_qty"
            ],
            row["rounding"],
        )

        if qty <= 0:
            continue

        result.append(
            {
                "item_code":
                    row["item_code"],
                "item_name":
                    row["item_name"],
                "qty":
                    qty,
                "uom":
                    row["uom"],
                "conversion_factor":
                    row[
                        "conversion_factor"
                    ],
                "stock_uom":
                    row["stock_uom"],
                "rounding":
                    row["rounding"],
                "raw_purchase_qty":
                    row[
                        "raw_purchase_qty"
                    ],
                "source_plans":
                    sorted(
                        row["plans"]
                    ),
            }
        )

    return sorted(
        result,
        key=lambda x: (
            x["item_code"],
            x["uom"],
        ),
    )


@frappe.whitelist(methods=["POST"])
def create_consolidated_material_request(
    plan_names,
):
    if isinstance(
        plan_names,
        str,
    ):
        plan_names = json.loads(
            plan_names
        )

    if not isinstance(plan_names, list) or any(
        not isinstance(name, str) or not name.strip() for name in plan_names
    ):
        frappe.throw("Select valid Production Plan names.")

    names = []

    for name in (
        plan_names or []
    ):
        if (
            name
            and name not in names
        ):
            names.append(name)

    if len(names) < 2:
        frappe.throw(
            "Select at least two "
            "Production Plans."
        )

    plans = [
        frappe.get_doc(
            "Catering Production Plan",
            name,
        )
        for name in names
    ]

    # Lock in deterministic order, shared with individual purchase creation.
    for plan in plans:
        plan.check_permission("write")
    for plan in sorted(plans, key=lambda doc: doc.name):
        plan._lock_for_purchase()

    existing = []

    for plan in plans:
        if int(plan.docstatus or 0) == 2:
            frappe.throw(f"Production Plan {plan.name} is cancelled.")
        if plan.calculation_status not in {
            "Calculated",
            "Reviewed",
        }:
            frappe.throw(
                f"Production Plan {plan.name} "
                "must be Calculated or Reviewed."
            )

        active = (
            plan._get_active_material_request()
        )

        if active:
            existing.append(
                (
                    plan.name,
                    active,
                )
            )

    if existing:
        active_names = {
            mr
            for plan, mr
            in existing
        }

        if (
            len(existing)
            == len(plans)
            and len(active_names)
            == 1
        ):
            frappe.get_doc("Material Request", next(iter(active_names))).check_permission("read")
            return {
                "material_request":
                    next(
                        iter(
                            active_names
                        )
                    ),
                "created":
                    False,
            }

        details = ", ".join(
            f"{plan}: {mr}"
            for plan, mr
            in existing
        )

        frappe.throw(
            "One or more Production Plans "
            "already have an active "
            "Material Request: "
            + details
        )

    requirement = (
        build_consolidated_requirement(
            plans
        )
    )

    if not requirement:
        frappe.throw(
            "There are no purchase "
            "requirements in the selected plans."
        )

    company = plans[
        0
    ]._default_company()

    digest = hashlib.sha1(
        "|".join(
            sorted(names)
        ).encode()
    ).hexdigest()[:8]

    mr = frappe.new_doc(
        "Material Request"
    )

    mr.material_request_type = (
        "Purchase"
    )

    mr.company = company
    mr.transaction_date = today()
    mr.schedule_date = today()

    mr.title = (
        "Catering Consolidated Purchase | "
        f"{today()} | {digest}"
    )

    mr.remarks = (
        "Catering Production Plans: "
        + ", ".join(names)
    )

    for item in requirement:
        mr.append(
            "items",
            {
                "item_code":
                    item[
                        "item_code"
                    ],
                "qty":
                    item["qty"],
                "uom":
                    item["uom"],
                "conversion_factor":
                    item[
                        "conversion_factor"
                    ],
                "stock_uom":
                    item[
                        "stock_uom"
                    ],
                "schedule_date":
                    today(),
            },
        )

    # Draft only.
    # Catering does not set Customer, Tax or Warehouse.
    mr.insert()

    for plan in plans:
        frappe.db.set_value(
            "Catering Production Plan",
            plan.name,
            "material_request",
            mr.name,
            update_modified=False,
        )

    return {
        "material_request":
            mr.name,
        "created":
            True,
        "plan_count":
            len(plans),
        "item_count":
            len(requirement),
    }
