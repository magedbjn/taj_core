from taj_core.catering.services.beneficiary_allocation import (
    allocate_beneficiaries,
)


def _base():
    return [
        {"client": "A", "buffet": "B1", "person_qty": 700},
        {"client": "B", "buffet": "B1", "person_qty": 300},
    ]


def _rule(location, value, mode="Fixed Persons"):
    return {
        "client": "A",
        "buffet": "B1",
        "location": location,
        "allocation_mode": mode,
        "value": value,
    }


def _reject(base, rules):
    try:
        allocate_beneficiaries(base, rules)
    except ValueError:
        return

    raise AssertionError("Invalid allocation accepted")


def test_beneficiary_no_adjustment():
    r = allocate_beneficiaries(_base(), [])
    assert r["base_persons"] == 1000
    assert r["effective_persons"] == 1000


def test_beneficiary_fixed_locations():
    r = allocate_beneficiaries(
        _base(),
        [_rule("Mina", 385), _rule("Arafat", 130)],
    )

    assert r["base_persons"] == 1000
    assert r["effective_persons"] == 815

    rows = {
        (x["client"], x["location"]): x["person_qty"]
        for x in r["rows"]
    }

    assert rows[("A", "Mina")] == 385
    assert rows[("A", "Arafat")] == 130
    assert rows[("B", None)] == 300


def test_beneficiary_percent_locations():
    r = allocate_beneficiaries(
        _base(),
        [
            _rule("Mina", 60, "Percent"),
            _rule("Arafat", 40, "Percent"),
        ],
    )

    assert r["effective_persons"] == 1000
    assert r["rows"][0]["person_qty"] == 420
    assert r["rows"][1]["person_qty"] == 280


def test_beneficiary_zero_service():
    r = allocate_beneficiaries(
        _base(), [_rule("Mina", 0)]
    )
    assert r["effective_persons"] == 300


def test_beneficiary_fixed_above_contract():
    r = allocate_beneficiaries(
        _base(), [_rule("Mina", 750)]
    )
    assert r["base_persons"] == 1000
    assert r["effective_persons"] == 1050


def test_beneficiary_duplicate_base():
    _reject(_base() + [_base()[0]], [])


def test_beneficiary_duplicate_location():
    _reject(
        _base(),
        [_rule("Mina", 100), _rule("Mina", 200)],
    )


def test_beneficiary_unknown_target():
    rule = _rule("Mina", 100)
    rule["client"] = "UNKNOWN"
    _reject(_base(), [rule])


def test_beneficiary_invalid_quantity():
    for value in (-1, 1.5, "NaN", "Infinity", None):
        _reject(_base(), [_rule("Mina", value)])


def test_beneficiary_invalid_percentage():
    _reject(
        _base(),
        [_rule("Mina", 90, "Percent")],
    )


def test_beneficiary_mixed_modes():
    _reject(
        _base(),
        [
            _rule("Mina", 50, "Percent"),
            _rule("Arafat", 100),
        ],
    )


def test_beneficiary_missing_location():
    _reject(_base(), [_rule(None, 100)])


def test_beneficiary_invalid_mode():
    _reject(_base(), [_rule("Mina", 100, "Unknown")])
