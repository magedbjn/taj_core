from taj_core.catering.services.beneficiary_allocation import (
    allocate_beneficiaries,
)
from taj_core.catering.services.person_rounding import (
    round_person_allocations,
)


def _base():
    return [
        {
            "client": "A",
            "buffet": "B1",
            "person_qty": 5773,
        },
        {
            "client": "B",
            "buffet": "B2",
            "person_qty": 5189,
        },
    ]


def _rules():
    return [
        {
            "client": "A",
            "buffet": "B1",
            "location": "Mina",
            "allocation_mode": "Fixed Persons",
            "value": 385,
        },
        {
            "client": "A",
            "buffet": "B1",
            "location": "Arafat",
            "allocation_mode": "Fixed Persons",
            "value": 130,
        },
    ]


def test_distribution_explicit_only():
    result = allocate_beneficiaries(
        _base(), _rules(), "Explicit Only"
    )

    assert result["effective_persons"] == 515
    assert len(result["rows"]) == 2


def test_distribution_retain_unspecified():
    result = allocate_beneficiaries(
        _base(), _rules(), "Retain Unspecified"
    )

    assert result["effective_persons"] == 5704


def test_distribution_explicit_without_rules():
    result = allocate_beneficiaries(
        _base(), [], "Explicit Only"
    )

    assert result["effective_persons"] == 10962


def test_distribution_invalid_policy():
    try:
        allocate_beneficiaries(
            _base(), _rules(), "Invalid"
        )
    except ValueError:
        return

    raise AssertionError("Invalid policy accepted.")


def test_distribution_explicit_zero():
    rules = _rules()

    for rule in rules:
        rule["value"] = 0

    result = allocate_beneficiaries(
        _base(), rules, "Explicit Only"
    )

    assert result["effective_persons"] == 0


def test_person_rounding_total():
    assert round_person_allocations(
        ["714.285714", "285.714286"]
    ) == [714, 286]


def test_person_rounding_half_up():
    assert round_person_allocations(
        ["0.5", "0.5", "0.5"]
    ) == [1, 1, 0]


def test_person_rounding_largest_remainder():
    assert round_person_allocations(
        ["10.1", "20.8", "30.1"]
    ) == [10, 21, 30]


def test_person_rounding_zero():
    assert round_person_allocations(
        [0, 0, 0]
    ) == [0, 0, 0]


def test_person_rounding_empty():
    assert round_person_allocations([]) == []


def test_person_rounding_invalid():
    for value in (-1, "NaN", "Infinity"):
        try:
            round_person_allocations([value])
        except ValueError:
            continue

        raise AssertionError("Invalid quantity accepted.")
