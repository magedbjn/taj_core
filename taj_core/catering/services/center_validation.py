from itertools import product

from taj_core.catering.services.beneficiary_allocation import (
    _number,
)
from taj_core.catering.services.linked_demand import (
    calculate_linked_demand,
)


def validate_linked_center(doc):
    policy = (
        doc.get("distribution_policy")
        or "Retain Unspecified"
    )

    if policy not in (
        "Retain Unspecified", "Explicit Only"
    ):
        raise ValueError("Invalid distribution policy.")

    contract = doc.get("contract_persons")

    if contract not in (None, ""):
        qty = _number(contract)

        if qty != qty.to_integral_value():
            raise ValueError(
                "Contract persons must be a whole number."
            )

    for table in ("clients", "buffets"):
        for row in doc.get(table) or []:
            qty = _number(row.get("base_persons"))

            if qty != qty.to_integral_value():
                raise ValueError(
                    "Base persons must be a whole number."
                )

    adjustments = (
        doc.get("attendance_adjustments") or []
    )

    splits = doc.get("location_splits") or []

    for row in adjustments:
        scope = row.get("scope")

        if scope not in ("Center", "Client", "Buffet"):
            raise ValueError("Invalid attendance scope.")

        if scope == "Client":
            if row.get("client"):
                raise ValueError(
                    "Linked demand requires Served Client "
                    "instead of Legacy Customer."
                )

            if not row.get("served_client"):
                raise ValueError("Served Client is required.")

        elif row.get("client") or row.get("served_client"):
            raise ValueError(
                "Client target requires Client scope."
            )

        if scope == "Buffet":
            if not row.get("buffet"):
                raise ValueError("Buffet is required.")

        elif row.get("buffet"):
            raise ValueError(
                "Buffet target requires Buffet scope."
            )

        kind = row.get("adjustment_type")

        if kind not in (
            "Closed", "Factor %", "Fixed Persons"
        ):
            raise ValueError("Invalid attendance adjustment.")

        if kind != "Closed":
            qty = _number(row.get("value"))

            if (
                kind == "Fixed Persons"
                and qty != qty.to_integral_value()
            ):
                raise ValueError(
                    "Fixed persons must be a whole number."
                )

    periods = {None}
    meals = {None}

    for row in list(adjustments) + list(splits):
        periods.add(row.get("service_period") or None)
        meals.add(row.get("meal_type") or None)

    # Include wildcard and overlapping service contexts.
    for period, meal in product(periods, meals):
        calculate_linked_demand(doc, period, meal)

    return True
