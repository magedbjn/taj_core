from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def _number(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Invalid attendance quantity.")

    if not result.is_finite() or result < 0:
        raise ValueError("Invalid attendance quantity.")

    return result


def normalize_legacy_attendance(row):
    base = _number(row["base_qty"])
    saved = _number(row["effective_qty"])
    reduction = _number(row["reduction_qty"])

    kind = row["exception_type"]

    if kind == "Percent":
        percent = _number(row["percent"])

        if percent > 100:
            raise ValueError("Invalid reduction percentage.")

        factor = Decimal("100") - percent

        raw = base * factor / Decimal("100")

        expected = raw.quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )

        adjustment_type = "Factor %"
        value = factor

    elif kind == "Fixed Qty":
        value = _number(row["fixed_qty"])
        expected = value
        raw = value
        adjustment_type = "Fixed Persons"

    else:
        raise ValueError("Unsupported attendance type.")

    if saved > base:
        raise ValueError("Historical attendance exceeds base.")

    if expected != saved:
        raise ValueError(
            f"Historical attendance mismatch: "
            f"expected {expected}, saved {saved}"
        )

    if abs(base - reduction - saved) > Decimal("1"):
        raise ValueError("Historical reduction mismatch.")

    return {
        "adjustment_type": adjustment_type,
        "value": value,
        "base_persons": base,
        "effective_persons": saved,
        "raw_effective_persons": raw,
        "rounding_difference": saved - raw,
        "historical_reduction": reduction,
    }
