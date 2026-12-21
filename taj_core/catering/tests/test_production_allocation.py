from taj_core.catering.services.production_allocation import (
    build_production_allocation,
)


def _row(client, buffet, location, qty):
    return {
        "client": client,
        "buffet": buffet,
        "location": location,
        "person_qty": qty,
    }


def _demand(rows, total):
    return {
        "rows": rows,
        "effective_persons": total,
    }


def _reject(demand):
    try:
        build_production_allocation(demand)
    except ValueError:
        return

    raise AssertionError(
        "Invalid allocation accepted."
    )


def test_production_same_location_group():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 1000),
            _row("B", "B2", "Mina", 1200),
            _row("C", "B3", "Mina", 878),
        ], 3078)
    )

    assert len(result["production_groups"]) == 1
    assert len(result["distribution_rows"]) == 3
    assert result["effective_persons"] == 3078


def test_production_separate_locations():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 385),
            _row("A", "B1", "Arafat", 130),
        ], 515)
    )

    assert len(result["production_groups"]) == 2
    assert result["effective_persons"] == 515


def test_production_fractional_persons():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 714.285714),
            _row("B", "B2", "Mina", 285.714286),
        ], 1000)
    )

    assert [
        r["person_qty"]
        for r in result["distribution_rows"]
    ] == [714, 286]


def test_production_fractional_locations():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 50.4),
            _row("B", "B2", "Arafat", 49.6),
        ], 100)
    )

    assert result["effective_persons"] == 100

    assert sum(
        r["person_qty"]
        for r in result["production_groups"]
    ) == 100


def test_production_shared_buffet():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 700),
            _row("B", "B1", "Mina", 300),
        ], 1000)
    )

    assert len(result["production_groups"]) == 1
    assert len(result["distribution_rows"]) == 2


def test_production_duplicate_allocation():
    row = _row("A", "B1", "Mina", 100)

    _reject(_demand([row, row], 200))


def test_production_invalid_total():
    _reject(_demand([
        _row("A", "B1", "Mina", 100),
    ], 101))


def test_production_invalid_quantity():
    for qty in (-1, "NaN", "Infinity"):
        _reject(_demand([
            _row("A", "B1", "Mina", qty),
        ], 100))


def test_production_missing_beneficiary():
    _reject(_demand([
        _row(None, "B1", "Mina", 100),
    ], 100))


def test_production_zero_demand():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 0),
        ], 0)
    )

    assert result["effective_persons"] == 0
    assert result["production_groups"] == []


def test_production_empty_demand():
    result = build_production_allocation(
        _demand([], 0)
    )

    assert result["distribution_rows"] == []


def test_production_deterministic_order():
    rows = [
        _row("B", "B2", "Mina", 50.5),
        _row("A", "B1", "Mina", 49.5),
    ]

    first = build_production_allocation(
        _demand(rows, 100)
    )

    second = build_production_allocation(
        _demand(list(reversed(rows)), 100)
    )

    assert first == second


def test_production_location_group_reference():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 385),
            _row("A", "B1", "Arafat", 130),
        ], 515)
    )

    groups = {
        r["production_group"]: r
        for r in result["production_groups"]
    }

    for row in result["distribution_rows"]:
        group = groups[row["production_group"]]

        assert group["location"] == row["location"]


def test_production_fixed_integer_preserved():
    result = build_production_allocation(
        _demand([
            _row("A", "B1", "Mina", 385),
            _row("B", "B2", "Mina", 130),
        ], 515)
    )

    assert [
        r["person_qty"]
        for r in result["distribution_rows"]
    ] == [385, 130]


def test_production_integer_with_fractional_neighbors():
    result = build_production_allocation(_demand([
        _row('A', 'B1', 'Mina', 100),
        _row('B', 'B2', 'Mina', '0.1'),
        _row('C', 'B3', 'Mina', '0.1'),
        _row('D', 'B4', 'Mina', '0.3'),
    ], '100.5'))
    assert [r['person_qty'] for r in result['distribution_rows']] == [100, 0, 0, 1]


def test_production_zero_rounded_location_retains_evidence():
    result = build_production_allocation(_demand([
        _row('A', 'B1', 'Mina', '0.2'),
        _row('B', 'B2', 'Arafat', 100),
    ], '100.2'))
    assert len(result['distribution_rows']) == 2
    assert len(result['production_groups']) == 1
