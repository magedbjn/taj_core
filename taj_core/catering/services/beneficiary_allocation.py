from collections import defaultdict
from decimal import Decimal, InvalidOperation


def _number(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Invalid allocation quantity.")

    if not result.is_finite() or result < 0:
        raise ValueError("Allocation quantity must be finite and nonnegative.")

    return result


def allocate_beneficiaries(
    base_rows, rules,
    distribution_policy="Retain Unspecified",
):
    """Allocate beneficiary/buffet demand without database writes.

    Fixed Persons replaces the selected operational quantity.
    Percent distributes the selected base quantity.
    Untargeted beneficiaries retain their base quantity.
    """

    if distribution_policy not in (
        "Retain Unspecified", "Explicit Only"
    ):
        raise ValueError("Invalid distribution policy.")

    base = {}
    groups = defaultdict(list)

    for row in base_rows:
        key = (row.get("client"), row.get("buffet"))

        if not all(key):
            raise ValueError("Client and buffet are required.")

        if key in base:
            raise ValueError("Duplicate client/buffet allocation.")

        base[key] = _number(row.get("person_qty"))

    for rule in rules:
        key = (rule.get("client"), rule.get("buffet"))

        if key not in base:
            raise ValueError("Unknown client/buffet allocation.")

        if not rule.get("location"):
            raise ValueError("Location is required.")

        groups[key].append(rule)

    rows = []

    for key, qty in base.items():
        selected = groups.get(key, [])

        if not selected:
            if (
                groups
                and distribution_policy == "Explicit Only"
            ):
                continue

            rows.append({
                "client": key[0],
                "buffet": key[1],
                "location": None,
                "person_qty": qty,
            })
            continue

        modes = {r.get("allocation_mode") for r in selected}

        if len(modes) != 1:
            raise ValueError("Mixed allocation modes are not allowed.")

        mode = next(iter(modes))

        if mode not in ("Percent", "Fixed Persons"):
            raise ValueError("Unknown allocation mode.")

        locations = set()
        values = []

        for rule in selected:
            location = rule["location"]

            if location in locations:
                raise ValueError("Duplicate allocation location.")

            locations.add(location)
            value = _number(rule.get("value"))

            if mode == "Fixed Persons":
                if value != value.to_integral_value():
                    raise ValueError("Fixed persons must be a whole number.")

            values.append((location, value))

        if mode == "Percent":
            if sum(v for _, v in values) != Decimal("100"):
                raise ValueError("Location percentages must total 100.")

        for location, value in values:
            allocated = (
                qty * value / Decimal("100")
                if mode == "Percent"
                else value
            )

            rows.append({
                "client": key[0],
                "buffet": key[1],
                "location": location,
                "person_qty": allocated,
            })

    return {
        "base_persons": sum(base.values(), Decimal("0")),
        "effective_persons": sum(
            (r["person_qty"] for r in rows),
            Decimal("0"),
        ),
        "rows": rows,
    }
