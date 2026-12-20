from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from taj_core.catering.services.beneficiary_allocation import (
    allocate_beneficiaries,
    _number,
)


ZERO = Decimal("0")
HUNDRED = Decimal("100")


def uses_linked_demand(doc):
    return bool(
        any(r.get("client") for r in doc.get("buffets") or [])
        or any(
            r.get("served_client")
            for r in doc.get("attendance_adjustments") or []
        )
        or any(
            r.get("client")
            or r.get("buffet")
            or r.get("allocation_mode") == "Fixed Persons"
            for r in doc.get("location_splits") or []
        )
    )


def _matches(row, period, meal):
    return (
        (not row.get("service_period")
         or row.get("service_period") == period)
        and
        (not row.get("meal_type")
         or row.get("meal_type") == meal)
    )


def _specificity(row):
    return (
        int(bool(row.get("service_period")))
        + int(bool(row.get("meal_type")))
    )


def _select(rows):
    if not rows:
        return []

    rank = max(_specificity(r) for r in rows)

    return [
        r for r in rows
        if _specificity(r) == rank
    ]


def _adjust(qty, rule):
    kind = rule.get("adjustment_type")

    if kind == "Closed":
        return ZERO

    value = _number(rule.get("value"))

    if kind == "Factor %":
        return (
            qty * value / HUNDRED
        ).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )

    if kind == "Fixed Persons":
        if value != value.to_integral_value():
            raise ValueError("Fixed Persons must be an integer.")
        return value

    raise ValueError("Unknown attendance adjustment.")


def _scale(rows, target):
    total = sum(
        (r["person_qty"] for r in rows),
        ZERO,
    )

    if total == 0:
        if target != 0:
            raise ValueError(
                "Cannot allocate persons to a zero base."
            )
        return

    remaining = target

    for index, row in enumerate(rows):
        if index == len(rows) - 1:
            qty = remaining
        else:
            qty = row["person_qty"] * target / total
            remaining -= qty

        row["person_qty"] = qty


def calculate_linked_demand(
    doc, service_period=None, meal_type=None
):
    clients = {}

    for row in doc.get("clients") or []:
        client = row.get("client")

        if not client or client in clients:
            raise ValueError("Invalid or duplicate client.")

        clients[client] = _number(
            row.get("base_persons")
        )

    if not clients:
        raise ValueError("Beneficiaries are required.")

    base = []
    keys = set()
    client_totals = defaultdict(lambda: ZERO)

    for row in doc.get("buffets") or []:
        client = row.get("client")
        buffet = row.get("buffet")

        if client not in clients or not buffet:
            raise ValueError(
                "Every buffet must have a valid beneficiary."
            )

        key = (client, buffet)

        if key in keys:
            raise ValueError("Duplicate client/buffet.")

        keys.add(key)

        qty = _number(row.get("base_persons"))

        client_totals[client] += qty

        base.append({
            "client": client,
            "buffet": buffet,
            "person_qty": qty,
        })

    if not base:
        raise ValueError("Linked buffets are required.")

    for client, qty in clients.items():
        if client_totals[client] != qty:
            raise ValueError(
                "Client and buffet base quantities differ."
            )

    base_total = sum(clients.values(), ZERO)

    adjustments = [
        r for r in doc.get("attendance_adjustments") or []
        if _matches(r, service_period, meal_type)
    ]

    grouped = defaultdict(list)

    for rule in adjustments:
        scope = rule.get("scope")

        if scope == "Center":
            target = None

        elif scope == "Client":
            new = rule.get("served_client")
            old = rule.get("client")

            if new and old and new != old:
                raise ValueError(
                    "Conflicting attendance client links."
                )

            target = new or old

            if target not in clients:
                raise ValueError(
                    "Unknown attendance beneficiary."
                )

        elif scope == "Buffet":
            target = rule.get("buffet")

            if target not in {b for _, b in keys}:
                raise ValueError("Unknown attendance buffet.")

        else:
            raise ValueError("Unknown attendance scope.")

        grouped[(scope, target)].append(rule)

    selected = {}

    for key, rules in grouped.items():
        active = _select(rules)

        if len(active) != 1:
            raise ValueError("Ambiguous attendance rules.")

        selected[key] = active[0]

    closed = set()

    # Apply client rules first, then buffet rules,
    # then the center-wide adjustment.

    for scope in ("Client", "Buffet", "Center"):
        for (kind, target), rule in selected.items():
            if kind != scope:
                continue

            rows = [
                r for r in base
                if scope == "Center"
                or (
                    scope == "Client"
                    and r["client"] == target
                )
                or (
                    scope == "Buffet"
                    and r["buffet"] == target
                )
            ]

            if rule.get("adjustment_type") == "Closed":
                for row in rows:
                    closed.add(
                        (row["client"], row["buffet"])
                    )

            active_rows = [
                r for r in rows
                if (r["client"], r["buffet"]) not in closed
            ]

            for row in rows:
                if (row["client"], row["buffet"]) in closed:
                    row["person_qty"] = ZERO

            if rule.get("adjustment_type") == "Closed":
                continue

            qty = sum(
                (r["person_qty"] for r in active_rows),
                ZERO,
            )

            target_qty = _adjust(qty, rule)

            if not active_rows and target_qty:
                raise ValueError(
                    "Attendance cannot reopen a closed allocation."
                )

            _scale(active_rows, target_qty)

    splits = [
        r for r in doc.get("location_splits") or []
        if _matches(r, service_period, meal_type)
    ]

    global_rules = []
    targeted = defaultdict(list)

    for row in splits:
        client = row.get("client")
        buffet = row.get("buffet")

        if not client and not buffet:
            global_rules.append(row)
            continue

        if (client, buffet) not in keys:
            raise ValueError(
                "Location split requires a valid client/buffet."
            )

        targeted[(client, buffet)].append(row)

    if global_rules and targeted:
        raise ValueError(
            "Global and targeted location rules cannot be mixed."
        )

    rules = []

    for key in keys:
        selected_rows = _select(
            global_rules or targeted.get(key, [])
        )

        for row in selected_rows:
            mode = row.get("allocation_mode") or "Percent"

            if global_rules and mode != "Percent":
                raise ValueError(
                    "Global location allocation must use Percent."
                )

            value = (
                row.get("fixed_persons")
                if mode == "Fixed Persons"
                else row.get("percent")
            )

            if (
                key in closed
                and mode == "Fixed Persons"
                and _number(value) > 0
            ):
                raise ValueError(
                    "Location allocation cannot reopen a closure."
                )

            rules.append({
                "client": key[0],
                "buffet": key[1],
                "location": row.get("location"),
                "allocation_mode": mode,
                "value": value,
            })

    policy = (
        doc.get("distribution_policy")
        or "Retain Unspecified"
    )

    result = allocate_beneficiaries(
        base,
        rules,
        distribution_policy=policy,
    )

    totals = defaultdict(lambda: ZERO)

    for row in result["rows"]:
        totals[row["client"]] += row["person_qty"]

    return {
        "demand_mode": "Beneficiary",
        "contract_persons": doc.get("contract_persons"),
        "base_persons": float(base_total),
        "effective_persons": float(
            result["effective_persons"]
        ),
        "clients": {
            client: float(totals[client])
            for client in clients
        },
        "rows": [
            dict(r, person_qty=float(r["person_qty"]))
            for r in result["rows"]
        ],
    }
