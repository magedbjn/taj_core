from taj_core.catering.services.legacy_attendance import (
    normalize_legacy_attendance,
)


def _row(base, saved, reduction, kind, value):
    return {
        "base_qty": base,
        "effective_qty": saved,
        "reduction_qty": reduction,
        "exception_type": kind,
        "percent": value if kind == "Percent" else 0,
        "fixed_qty": value if kind == "Fixed Qty" else 0,
    }


def test_legacy_attendance_percent():
    result = normalize_legacy_attendance(
        _row(1000, 800, 200, "Percent", 20)
    )

    assert result["value"] == 80
    assert result["effective_persons"] == 800


def test_legacy_attendance_half_up():
    result = normalize_legacy_attendance(
        _row(3951, 1976, 1976, "Percent", 50)
    )

    assert result["effective_persons"] == 1976
    assert result["rounding_difference"] == 0.5


def test_legacy_attendance_fixed_remaining():
    result = normalize_legacy_attendance(
        _row(5189, 692, 4497, "Fixed Qty", 692)
    )

    assert result["value"] == 692
    assert result["effective_persons"] == 692


def test_legacy_attendance_fixed_full():
    result = normalize_legacy_attendance(
        _row(5189, 5189, 0, "Fixed Qty", 5189)
    )

    assert result["effective_persons"] == 5189


def test_legacy_attendance_zero():
    result = normalize_legacy_attendance(
        _row(1000, 0, 1000, "Fixed Qty", 0)
    )

    assert result["effective_persons"] == 0


def test_legacy_attendance_invalid():
    for value in (-1, 101, "NaN", "Infinity"):
        try:
            normalize_legacy_attendance(
                _row(100, 50, 50, "Percent", value)
            )
        except ValueError:
            continue

        raise AssertionError("Invalid attendance accepted")


def test_legacy_attendance_saved_mismatch():
    try:
        normalize_legacy_attendance(
            _row(1000, 700, 300, "Percent", 20)
        )
    except ValueError:
        return

    raise AssertionError("Historical mismatch accepted")
