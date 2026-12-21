from unittest.mock import patch

import frappe

from taj_core.catering.doctype.catering_production_plan.catering_production_plan import (
    CateringProductionPlan,
)
from taj_core.catering.services.calculation_engine import (
    calculate_dish_doc,
)


def _plan(rules):
    plan = CateringProductionPlan.__new__(
        CateringProductionPlan
    )

    normalized_rules = []

    for rule in rules:
        rule = dict(rule)

        if (
            rule.get("adjustment_type")
            in ("Add Qty", "Override")
            and not rule.get("uom")
        ):
            # Test fixture DISH is explicitly 1 Kg/person.
            # Quantity adjustments therefore require Kg.
            rule["uom"] = "Kg"

        normalized_rules.append(
            frappe._dict(rule)
        )

    plan.dish_adjustments = normalized_rules
    return plan


def _test_dish_doc():
    """Pure deterministic fixture for adjustment-scope tests.

    DISH intentionally uses 1 Kg per person so the legacy
    scope tests remain easy to read while Add Qty / Override
    are now verified as quantity semantics, not person semantics.
    """
    return frappe._dict(
        {
            "name": "DISH",
            "dish_name": "DISH",
            "production_mode": "No Kitchen",
            "serving_qty": 1,
            "serving_uom": "Kg",
            "serving_for_qty": 1,
            "serving_for_uom": "Person",
            "expected_increase_percent": 0,
        }
    )


def _rows():
    return [
        frappe._dict(
            location="Mina",
            buffet="B1",
            person_qty=100,
        ),
        frappe._dict(
            location="Mina",
            buffet="B2",
            person_qty=100,
        ),
        frappe._dict(
            location="Arafat",
            buffet="B3",
            person_qty=200,
        ),
    ]


def _factor(
    rules,
    location,
):
    plan = _plan(rules)

    with patch(
        "taj_core.catering.doctype."
        "catering_production_plan."
        "catering_production_plan."
        "frappe.get_doc",
        return_value=_test_dish_doc(),
    ):
        scopes = (
            plan._build_dish_adjustment_scopes(
                _rows()
            )
        )

    factors = (
        plan._dish_factors_for_demand_row(
            location=location,
            buffet="X",
            row_persons=100,
            scopes=scopes,
        )
    )

    return factors.get(
        "DISH",
        1.0,
    )


def test_general_percentage_adjustment():
    factor = _factor(
        [
            {
                "dish": "DISH",
                "location": None,
                "adjustment_type": (
                    "Percentage"
                ),
                "value": 20,
            }
        ],
        "Mina",
    )

    assert factor == 1.2


def test_negative_percentage_adjustment():
    factor = _factor(
        [
            {
                "dish": "DISH",
                "location": None,
                "adjustment_type": (
                    "Percentage"
                ),
                "value": -10,
            }
        ],
        "Mina",
    )

    assert factor == 0.9


def test_general_add_qty_applies_once():
    plan = _plan(
        [
            {
                "dish": "DISH",
                "location": None,
                "adjustment_type": (
                    "Add Qty"
                ),
                "value": 50,
            }
        ]
    )

    with patch(
        "taj_core.catering.doctype."
        "catering_production_plan."
        "catering_production_plan."
        "frappe.get_doc",
        return_value=_test_dish_doc(),
    ):
        scopes = (
            plan._build_dish_adjustment_scopes(
                _rows()
            )
        )

    factor = scopes[
        "general"
    ]["DISH"]["factor"]

    assert factor == 1.125

    total = sum(
        row.person_qty * factor
        for row in _rows()
    )

    assert total == 450


def test_general_override_applies_once():
    plan = _plan(
        [
            {
                "dish": "DISH",
                "location": None,
                "adjustment_type": (
                    "Override"
                ),
                "value": 300,
            }
        ]
    )

    with patch(
        "taj_core.catering.doctype."
        "catering_production_plan."
        "catering_production_plan."
        "frappe.get_doc",
        return_value=_test_dish_doc(),
    ):
        scopes = (
            plan._build_dish_adjustment_scopes(
                _rows()
            )
        )

    factor = scopes[
        "general"
    ]["DISH"]["factor"]

    assert factor == 0.75

    total = sum(
        row.person_qty * factor
        for row in _rows()
    )

    assert total == 300


def test_location_add_qty_applies_once():
    plan = _plan(
        [
            {
                "dish": "DISH",
                "location": "Mina",
                "adjustment_type": (
                    "Add Qty"
                ),
                "value": 50,
            }
        ]
    )

    with patch(
        "taj_core.catering.doctype."
        "catering_production_plan."
        "catering_production_plan."
        "frappe.get_doc",
        return_value=_test_dish_doc(),
    ):
        scopes = (
            plan._build_dish_adjustment_scopes(
                _rows()
            )
        )

    factors = [
        plan._dish_factors_for_demand_row(
            location="Mina",
            buffet=row.buffet,
            row_persons=row.person_qty,
            scopes=scopes,
        ).get(
            "DISH",
            1.0,
        )
        for row in _rows()[:2]
    ]

    assert factors == [
        1.25,
        1.25,
    ]

    mina_total = sum(
        row.person_qty * factor
        for row, factor in zip(
            _rows()[:2],
            factors,
        )
    )

    assert mina_total == 250


def test_location_override_applies_once():
    factor = _factor(
        [
            {
                "dish": "DISH",
                "location": "Mina",
                "adjustment_type": (
                    "Override"
                ),
                "value": 150,
            }
        ],
        "Mina",
    )

    assert factor == 0.75


def test_location_rule_overrides_general():
    plan = _plan(
        [
            {
                "dish": "DISH",
                "location": None,
                "adjustment_type": (
                    "Percentage"
                ),
                "value": 10,
            },
            {
                "dish": "DISH",
                "location": "Mina",
                "adjustment_type": (
                    "Percentage"
                ),
                "value": 20,
            },
        ]
    )

    with patch(
        "taj_core.catering.doctype."
        "catering_production_plan."
        "catering_production_plan."
        "frappe.get_doc",
        return_value=_test_dish_doc(),
    ):
        scopes = (
            plan._build_dish_adjustment_scopes(
                _rows()
            )
        )

    mina = (
        plan._dish_factors_for_demand_row(
            "Mina",
            "B1",
            100,
            scopes,
        )["DISH"]
    )

    arafat = (
        plan._dish_factors_for_demand_row(
            "Arafat",
            "B3",
            200,
            scopes,
        )["DISH"]
    )

    assert mina == 1.2
    assert arafat == 1.1


def test_adjustment_never_negative():
    factor = _factor(
        [
            {
                "dish": "DISH",
                "location": None,
                "adjustment_type": (
                    "Add Qty"
                ),
                "value": -1000,
            }
        ],
        "Mina",
    )

    assert factor == 0


def test_downstream_recalculation_simple_dish():
    dish = {
        "name": "Boiled Eggs",
        "dish_name": "Boiled Eggs",
        "production_mode": "Cook / Steam",
        "serving_qty": 1,
        "serving_uom": "Piece",
        "serving_for_qty": 1,
        "serving_for_uom": "Person",
        "expected_increase_percent": 0,
        "purchase_required": 1,
        "purchase_uom": "Carton",
        "purchase_pack_qty": 100,
        "purchase_pack_content_uom": "Piece",
        "purchase_rounding": "Round Up",
        "issue_required": 1,
        "issue_uom": "Tray",
        "issue_conversion_qty": 25,
        "issue_conversion_uom": "Piece",
        "issue_rounding": "Round Up",
        "output_uom": "Chafing Dish",
        "output_container_capacity_qty": 50,
        "output_container_capacity_uom": "Piece",
        "output_full_units_only": 1,
        "default_workstation": "Steamer",
        "workstation_load_qty": 2,
        "workstation_load_uom": (
            "Chafing Dish"
        ),
    }

    base = calculate_dish_doc(
        dish,
        person_qty=200,
    )

    adjusted = calculate_dish_doc(
        dish,
        person_qty=200,
        demand_factor=1.25,
    )

    b = base["rows"][0]
    a = adjusted["rows"][0]

    assert b["production_qty"] == 200
    assert b["purchase_qty"] == 2
    assert b["issue_qty"] == 8
    assert b["runs"] == 2
    assert b["output_qty"] == 4

    assert a["production_qty"] == 250
    assert a["purchase_qty"] == 3
    assert a["issue_qty"] == 10
    assert a["runs"] == 3
    assert a["output_qty"] == 5


def test_expected_increase_then_adjustment():
    dish = {
        "name": "Egg",
        "dish_name": "Egg",
        "production_mode": "No Kitchen",
        "serving_qty": 1,
        "serving_uom": "Piece",
        "serving_for_qty": 1,
        "serving_for_uom": "Person",
        "expected_increase_percent": 20,
        "purchase_required": 0,
        "issue_required": 0,
    }

    result = calculate_dish_doc(
        dish,
        person_qty=100,
        demand_factor=1.5,
    )

    row = result["rows"][0]

    assert row["base_demand_qty"] == 150
    assert row["increase_qty"] == 30
    assert row["effective_demand_qty"] == 180

def test_generate_plan_sets_calculation_status():
    """generate_plan persists its state in calculation_status."""
    from unittest.mock import patch

    import frappe

    plan = frappe.get_doc({
        "doctype": "Catering Production Plan",
        "center": "CENTER",
        "catering_menu": "MENU",
        "service_period": "PERIOD",
        "meal_type": None,
    })

    demand = {
        "base_persons": 1,
        "effective_persons": 1,
        "rows": [
            frappe._dict(
                location=None,
                buffet=None,
                person_qty=1,
            )
        ],
    }

    menu_result = {
        "person_qty": 1,
        "rows": [],
    }

    with patch(
        "taj_core.catering.services.menu_validation.require_menu"
    ) as require_menu_mock, patch(
        "taj_core.catering.services."
        "demand_engine."
        "get_center_demand",
        return_value=demand,
    ), patch(
        "taj_core.catering.doctype."
        "catering_production_plan."
        "catering_production_plan."
        "calculate_menu_plan",
        return_value=menu_result,
    ):
        result = plan.generate_plan()

    require_menu_mock.assert_called_once_with("MENU")
    assert result["person_qty"] == 1
    assert plan.person_qty == 1
    assert plan.calculation_status == "Calculated"
    assert not getattr(plan, "status", None)
