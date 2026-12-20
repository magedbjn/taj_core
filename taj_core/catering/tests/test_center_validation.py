from taj_core.catering.services.center_validation import (
    validate_linked_center,
)


def _doc():
    return {
        "contract_persons": 1000,
        "distribution_policy": "Explicit Only",
        "clients": [
            {"client": "A", "base_persons": 700},
            {"client": "B", "base_persons": 300},
        ],
        "buffets": [
            {
                "client": "A",
                "buffet": "B1",
                "base_persons": 700,
            },
            {
                "client": "B",
                "buffet": "B1",
                "base_persons": 300,
            },
        ],
        "attendance_adjustments": [],
        "location_splits": [],
    }


def _reject(doc):
    try:
        validate_linked_center(doc)
    except ValueError:
        return

    raise AssertionError("Invalid center accepted.")


def test_center_shared_buffet():
    assert validate_linked_center(_doc())


def test_center_duplicate_beneficiary_buffet():
    doc = _doc()
    doc["buffets"].append(dict(doc["buffets"][0]))
    _reject(doc)


def test_center_mixed_buffet_mode():
    doc = _doc()
    doc["buffets"][0]["client"] = None
    _reject(doc)


def test_center_beneficiary_total_mismatch():
    doc = _doc()
    doc["buffets"][0]["base_persons"] = 699
    _reject(doc)


def test_center_contract_difference():
    doc = _doc()
    doc["contract_persons"] = 900
    assert validate_linked_center(doc)


def test_center_invalid_contract():
    doc = _doc()
    doc["contract_persons"] = -1
    _reject(doc)


def test_center_fractional_base():
    doc = _doc()
    doc["clients"][0]["base_persons"] = 700.5
    doc["buffets"][0]["base_persons"] = 700.5
    _reject(doc)


def test_center_fixed_location():
    doc = _doc()
    doc["location_splits"] = [{
        "client": "A",
        "buffet": "B1",
        "location": "Mina",
        "service_period": "Day 8",
        "meal_type": "Lunch",
        "allocation_mode": "Fixed Persons",
        "fixed_persons": 385,
    }]
    assert validate_linked_center(doc)


def test_center_unknown_location_target():
    doc = _doc()
    doc["location_splits"] = [{
        "client": "UNKNOWN",
        "buffet": "B1",
        "location": "Mina",
        "allocation_mode": "Fixed Persons",
        "fixed_persons": 100,
    }]
    _reject(doc)


def test_center_invalid_percent_total():
    doc = _doc()
    doc["location_splits"] = [{
        "client": "A",
        "buffet": "B1",
        "location": "Mina",
        "allocation_mode": "Percent",
        "percent": 90,
    }]
    _reject(doc)


def test_center_served_client_adjustment():
    doc = _doc()
    doc["attendance_adjustments"] = [{
        "scope": "Client",
        "served_client": "A",
        "adjustment_type": "Factor %",
        "value": 50,
    }]
    assert validate_linked_center(doc)


def test_center_legacy_customer_in_linked_mode():
    doc = _doc()
    doc["attendance_adjustments"] = [{
        "scope": "Client",
        "client": "A",
        "adjustment_type": "Factor %",
        "value": 50,
    }]
    _reject(doc)


def test_center_ambiguous_wildcard_adjustments():
    doc = _doc()
    doc["attendance_adjustments"] = [
        {
            "scope": "Center",
            "service_period": "Day 8",
            "adjustment_type": "Factor %",
            "value": 50,
        },
        {
            "scope": "Center",
            "meal_type": "Lunch",
            "adjustment_type": "Factor %",
            "value": 60,
        },
    ]
    _reject(doc)


def test_center_closure_cannot_be_reopened():
    doc = _doc()

    doc["attendance_adjustments"] = [{
        "scope": "Client",
        "served_client": "A",
        "adjustment_type": "Closed",
    }]

    doc["location_splits"] = [{
        "client": "A",
        "buffet": "B1",
        "location": "Mina",
        "allocation_mode": "Fixed Persons",
        "fixed_persons": 100,
    }]

    _reject(doc)
