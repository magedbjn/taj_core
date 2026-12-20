from taj_core.catering.services.grouping_guard import (
    validate_grouped_adjustments,
)


def test_grouping_guard_no_adjustments():
    assert validate_grouped_adjustments([])


def test_grouping_guard_general_adjustment():
    assert validate_grouped_adjustments([
        {
            "dish": "D1",
            "buffet": None,
        }
    ])


def test_grouping_guard_location_adjustment():
    assert validate_grouped_adjustments([
        {
            "dish": "D1",
            "location": "Mina",
            "buffet": None,
        }
    ])


def test_grouping_guard_buffet_adjustment():
    try:
        validate_grouped_adjustments([
            {
                "dish": "D1",
                "buffet": "B1",
            }
        ])
    except ValueError:
        return

    raise AssertionError(
        "Buffet adjustment was silently ignored."
    )
