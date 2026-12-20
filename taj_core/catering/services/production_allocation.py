from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from taj_core.catering.services.beneficiary_allocation import (
    _number,
)
from taj_core.catering.services.person_rounding import (
    round_person_allocations,
)


def _sort_key(value):
    return str(value or "")


def build_production_allocation(demand):
    """
    Build production groups and beneficiary distribution rows.

    Input must represent one center, menu, service period and meal.
    Production is grouped by location within that context.

    No recipe quantities are calculated here.
    No database records are created or modified.
    """

    source = demand.get("rows") or []

    expected = _number(
        demand.get("effective_persons")
    )

    normalized = []
    seen = set()

    for row in source:
        client = row.get("client")
        buffet = row.get("buffet")
        location = row.get("location") or None

        if not client or not buffet:
            raise ValueError(
                "Beneficiary and buffet are required."
            )

        key = (client, buffet, location)

        if key in seen:
            raise ValueError(
                "Duplicate distribution allocation."
            )

        seen.add(key)

        normalized.append({
            "client": client,
            "buffet": buffet,
            "location": location,
            "person_qty": _number(
                row.get("person_qty")
            ),
        })

    actual = sum(
        (r["person_qty"] for r in normalized),
        Decimal("0"),
    )

    if abs(actual - expected) > Decimal("0.0000001"):
        raise ValueError(
            "Demand and distribution totals differ."
        )

    normalized.sort(
        key=lambda r: (
            _sort_key(r["location"]),
            _sort_key(r["client"]),
            _sort_key(r["buffet"]),
        )
    )

    by_location = defaultdict(list)

    for row in normalized:
        by_location[row["location"]].append(row)

    locations = sorted(
        by_location,
        key=_sort_key,
    )

    location_quantities = [
        sum(
            (
                r["person_qty"]
                for r in by_location[location]
            ),
            Decimal("0"),
        )
        for location in locations
    ]

    location_targets = round_person_allocations(
        location_quantities
    )

    groups = []
    distribution = []

    for location, target in zip(
        locations, location_targets
    ):
        rows = by_location[location]

        raw = sum(
            (r["person_qty"] for r in rows),
            Decimal("0"),
        )

        if raw == 0:
            if target != 0:
                raise ValueError(
                    "Invalid zero-demand location."
                )
            continue

        scaled = [
            r["person_qty"] * Decimal(target) / raw
            for r in rows
        ]

        quantities = round_person_allocations(
            scaled
        )

        if sum(quantities) != target:
            raise ValueError(
                "Location allocation total mismatch."
            )

        if target == 0:
            continue

        group_id = "PG-%04d" % (
            len(groups) + 1
        )

        groups.append({
            "production_group": group_id,
            "location": location,
            "buffet": None,
            "person_qty": target,
        })

        for row, qty in zip(rows, quantities):
            distribution.append({
                "production_group": group_id,
                "client": row["client"],
                "buffet": row["buffet"],
                "location": location,
                "raw_person_qty": str(
                    row["person_qty"]
                ),
                "person_qty": qty,
            })

    effective = sum(
        r["person_qty"] for r in groups
    )

    distributed = sum(
        r["person_qty"] for r in distribution
    )

    expected_integer = int(
        expected.quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )

    if effective != expected_integer:
        raise ValueError(
            "Production total mismatch."
        )

    if distributed != effective:
        raise ValueError(
            "Distribution total mismatch."
        )

    return {
        "raw_effective_persons": str(expected),
        "effective_persons": effective,
        "production_groups": groups,
        "distribution_rows": distribution,
    }
