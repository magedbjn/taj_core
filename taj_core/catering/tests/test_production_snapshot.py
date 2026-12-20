from taj_core.catering.services.production_snapshot import (
    validate_production_snapshot,
    prepare_distribution_snapshot,
)


def _distribution():
    return [
        {
            "production_group": "PG-1",
            "client": "A",
            "buffet": "B1",
            "location": "Mina",
            "person_qty": 385,
        },
        {
            "production_group": "PG-2",
            "client": "A",
            "buffet": "B1",
            "location": "Arafat",
            "person_qty": 130,
        },
    ]


def _production():
    return [
        {
            "production_group": "PG-1",
            "location": "Mina",
        },
        {
            "production_group": "PG-2",
            "location": "Arafat",
        },
    ]


def _reject(persons, distribution, production):
    try:
        validate_production_snapshot(
            persons,
            distribution,
            production,
        )
    except ValueError:
        return

    raise AssertionError("Invalid snapshot accepted.")


def test_snapshot_valid():
    assert validate_production_snapshot(
        515, _distribution(), _production()
    )


def test_snapshot_total_mismatch():
    _reject(516, _distribution(), _production())


def test_snapshot_duplicate_allocation():
    rows = _distribution()
    rows.append(dict(rows[0]))

    _reject(900, rows, _production())


def test_snapshot_missing_group():
    rows = _production()
    rows[0]["production_group"] = "UNKNOWN"

    _reject(515, _distribution(), rows)


def test_snapshot_wrong_location():
    rows = _production()
    rows[0]["location"] = "Arafat"

    _reject(515, _distribution(), rows)


def test_snapshot_missing_production():
    _reject(515, _distribution(), _production()[:1])


def test_snapshot_fractional_persons():
    rows = _distribution()
    rows[0]["person_qty"] = 385.5

    _reject(515.5, rows, _production())


def test_snapshot_negative_persons():
    rows = _distribution()
    rows[0]["person_qty"] = -385

    _reject(515, rows, _production())


def test_snapshot_missing_client():
    rows = _distribution()
    rows[0]["client"] = None

    _reject(515, rows, _production())


def test_snapshot_zero_service():
    _reject(0, [], [])


def test_snapshot_name_preservation():
    rows = _distribution()

    result = prepare_distribution_snapshot(
        rows,
        resolve_name=lambda dt, name, field: "Name " + name,
    )

    assert result[0]["client_name_snapshot"] == "Name A"
    assert result[0]["buffet_name_snapshot"] == "Name B1"
    assert result[0]["location_name_snapshot"] == "Name Mina"

    assert "client_name_snapshot" not in rows[0]


def test_snapshot_missing_master():
    try:
        prepare_distribution_snapshot(
            _distribution(),
            resolve_name=lambda *args: None,
        )
    except ValueError:
        return

    raise AssertionError("Missing master accepted.")
