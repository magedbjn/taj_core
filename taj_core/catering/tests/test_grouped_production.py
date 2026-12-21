from taj_core.catering.services.grouped_production import (
    calculate_grouped_production,
)


def _row(client, location, qty):
    return {
        "client": client,
        "buffet": "B1",
        "location": location,
        "person_qty": qty,
    }


def _calculate(rows, factors=None, empty=False):
    calls = []

    def scopes(groups):
        return {
            "total": sum(
                g["person_qty"]
                for g in groups
            )
        }

    def get_factors(**kwargs):
        return (factors or {}).get(
            kwargs["location"], {}
        )

    def menu(**kwargs):
        calls.append(kwargs)

        return {
            "rows": [] if empty else [{
                "dish": "D1",
                "person_qty": kwargs["person_qty"],
            }]
        }

    result = calculate_grouped_production(
        demand={
            "rows": rows,
            "effective_persons": sum(
                r["person_qty"] for r in rows
            ),
        },
        menu_name="Menu A",
        service_period="Day 8",
        meal_type="Lunch",
        build_scopes=scopes,
        get_factors=get_factors,
        calculate_menu=menu,
    )

    return result, calls


def test_grouped_production_single_calculation():
    result, calls = _calculate([
        _row("A", "Mina", 1000),
        _row("B", "Mina", 1200),
        _row("C", "Mina", 878),
    ])

    assert len(calls) == 1
    assert calls[0]["person_qty"] == 3078
    assert len(result["distribution_rows"]) == 3


def test_grouped_production_location_isolation():
    result, calls = _calculate([
        _row("A", "Mina", 385),
        _row("A", "Arafat", 130),
    ])

    assert len(calls) == 2

    assert sorted(
        c["person_qty"] for c in calls
    ) == [130, 385]

    assert len(result["rows"]) == 2
    assert {c["service_location"]: c["person_qty"] for c in calls} == {"Mina": 385, "Arafat": 130}


def test_grouped_production_adjustment_factors():
    result, calls = _calculate([
        _row("A", "Mina", 385),
        _row("B", "Arafat", 130),
    ], factors={
        "Mina": {"D1": 1.2},
        "Arafat": {"D1": 0.5},
    })

    by_persons = {
        c["person_qty"]:
        c["dish_demand_factors"]
        for c in calls
    }

    assert by_persons[385] == {"D1": 1.2}
    assert by_persons[130] == {"D1": 0.5}


def test_grouped_production_service_context():
    result, calls = _calculate([
        _row("A", "Mina", 100),
    ])

    assert calls[0]["menu_name"] == "Menu A"
    assert calls[0]["service_period"] == "Day 8"
    assert calls[0]["meal_type"] == "Lunch"


def test_grouped_production_reference():
    result, calls = _calculate([
        _row("A", "Mina", 100),
    ])

    assert (
        result["rows"][0]["production_group"]
        == result["distribution_rows"][0]["production_group"]
    )


def test_grouped_production_zero_rejected():
    try:
        _calculate([
            _row("A", "Mina", 0),
        ])
    except ValueError:
        return

    raise AssertionError("Zero production accepted.")


def test_grouped_production_empty_menu_rejected():
    try:
        _calculate([
            _row("A", "Mina", 100),
        ], empty=True)
    except ValueError:
        return

    raise AssertionError("Empty menu accepted.")
