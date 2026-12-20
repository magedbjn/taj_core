from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

from taj_core.catering.services.beneficiary_allocation import (
    _number,
)


def round_person_allocations(values):
    quantities = [_number(v) for v in values]

    total = sum(quantities, Decimal("0"))

    target = int(total.quantize(
        Decimal("1"),
        rounding=ROUND_HALF_UP,
    ))

    rounded = [
        int(q.to_integral_value(rounding=ROUND_FLOOR))
        for q in quantities
    ]

    remaining = target - sum(rounded)

    ranked = sorted(
        range(len(quantities)),
        key=lambda i: (
            -(quantities[i] - rounded[i]),
            i,
        ),
    )

    for i in ranked[:remaining]:
        rounded[i] += 1

    if sum(rounded) != target:
        raise ValueError("Person allocation total mismatch.")

    return rounded
