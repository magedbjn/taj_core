from decimal import Decimal, InvalidOperation


def _persons(value):
    try:
        qty = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Invalid person quantity.")

    if (
        not qty.is_finite()
        or qty < 0
        or qty != qty.to_integral_value()
    ):
        raise ValueError(
            "Person quantity must be a non-negative integer."
        )

    return int(qty)


def validate_production_snapshot(
    person_qty,
    distribution_rows,
    production_rows,
):
    expected = _persons(person_qty)

    if expected <= 0:
        raise ValueError(
            "Effective persons must be greater than zero."
        )

    if not distribution_rows or not production_rows:
        raise ValueError(
            "Production and distribution details are required."
        )

    groups = {}
    allocations = set()
    total = 0

    for row in distribution_rows:
        group = row.get("production_group")
        client = row.get("client")
        buffet = row.get("buffet")
        location = row.get("location") or None

        if not group or not client or not buffet:
            raise ValueError(
                "Incomplete beneficiary allocation."
            )

        key = (client, buffet, location)

        if key in allocations:
            raise ValueError(
                "Duplicate beneficiary allocation."
            )

        allocations.add(key)

        qty = _persons(row.get("person_qty"))

        if group not in groups:
            groups[group] = {
                "location": location,
                "persons": 0,
            }

        if groups[group]["location"] != location:
            raise ValueError(
                "Production group contains different locations."
            )

        groups[group]["persons"] += qty
        total += qty

    if total != expected:
        raise ValueError(
            "Distribution total does not match effective persons."
        )

    used_groups = set()

    for row in production_rows:
        group = row.get("production_group")

        if group not in groups:
            raise ValueError(
                "Production row has an unknown group."
            )

        location = row.get("location") or None

        if location != groups[group]["location"]:
            raise ValueError(
                "Production and distribution locations differ."
            )

        used_groups.add(group)

    positive_groups = {
        key for key, group in groups.items()
        if group["persons"] > 0
    }

    if used_groups != positive_groups:
        raise ValueError(
            "Production groups do not match positive allocations."
        )

    return True


def prepare_distribution_snapshot(
    distribution_rows,
    resolve_name,
):
    result = []

    for row in distribution_rows:
        entry = dict(row)

        entry["person_qty"] = _persons(
            row.get("person_qty")
        )

        if row.get("raw_person_qty") is not None:
            entry["raw_person_qty"] = str(
                row["raw_person_qty"]
            )

        for field, doctype, label in (
            ("client", "Catering Client", "client_name"),
            ("buffet", "Catering Buffet", "buffet_name"),
            ("location", "Catering Location", "location"),
        ):
            reference = row.get(field)

            entry[field + "_name_snapshot"] = (
                resolve_name(doctype, reference, label)
                if reference else None
            )

            if reference and not entry[field + "_name_snapshot"]:
                raise ValueError(
                    f"Missing {doctype}: {reference}"
                )

        result.append(entry)

    return result
