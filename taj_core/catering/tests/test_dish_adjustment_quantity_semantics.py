import frappe

from taj_core.catering.doctype.catering_production_plan.catering_production_plan import (
    CateringProductionPlan,
)
from taj_core.catering.services.calculation_engine import (
    calculate_dish_doc,
)


def test_factor_uses_base_demand_not_persons():
    # 1000 persons may require only 100 Kg.
    # +50 Kg means 150 Kg, therefore factor 1.5.
    factor = (
        CateringProductionPlan
        ._adjustment_factor(
            100,
            "Add Qty",
            50,
        )
    )

    assert factor == 1.5


def test_override_uses_base_demand_not_persons():
    # 1000 persons may require 100 Kg.
    # Override 80 Kg => factor 0.8.
    factor = (
        CateringProductionPlan
        ._adjustment_factor(
            100,
            "Override",
            80,
        )
    )

    assert factor == 0.8


def test_percentage_semantics_unchanged():
    assert (
        CateringProductionPlan
        ._adjustment_factor(
            100,
            "Percentage",
            20,
        )
        == 1.2
    )

    assert (
        CateringProductionPlan
        ._adjustment_factor(
            100,
            "Percentage",
            -10,
        )
        == 0.9
    )


def test_add_qty_recalculates_simple_dish_downstream():
    dish = {
        "name": "Cucumber",
        "dish_name": "Cucumber",
        "production_mode": "Preparation Only",
        "serving_qty": 0.2,
        "serving_uom": "Kg",
        "serving_for_qty": 1,
        "serving_for_uom": "Person",
        "expected_increase_percent": 0,
        "purchase_required": 1,
        "purchase_uom": "Kg",
        "purchase_rounding": "Exact",
        "issue_required": 1,
        "issue_uom": "Kg",
        "issue_rounding": "Exact",
        "output_uom": "Chafing Dish",
        "output_container_capacity_qty": 3.5,
        "output_container_capacity_uom": "Kg",
        "output_full_units_only": 1,
    }

    base = calculate_dish_doc(
        dish,
        person_qty=100,
    )

    base_row = base["rows"][0]

    assert (
        base_row["base_demand_qty"]
        == 20
    )

    # +10 Kg on 20 Kg Base Demand.
    factor = (
        CateringProductionPlan
        ._adjustment_factor(
            base_row[
                "base_demand_qty"
            ],
            "Add Qty",
            10,
        )
    )

    assert factor == 1.5

    adjusted = calculate_dish_doc(
        dish,
        person_qty=100,
        demand_factor=factor,
    )

    row = adjusted["rows"][0]

    assert (
        row["base_demand_qty"]
        == 30
    )

    assert (
        row["effective_demand_qty"]
        == 30
    )

    # Preparation Only applies the existing preparation
    # yield after Base / Effective Demand.
    #
    # 30 Kg effective demand -> 31.5 Kg production at
    # the configured 95.238...% preparation yield.
    assert (
        row["production_qty"]
        == 31.5
    )

    assert (
        row["purchase_qty"]
        == 31.5
    )

    assert (
        row["issue_qty"]
        == 31.5
    )

    assert (
        row["output_qty"]
        == 9
    )


def test_adjustment_occurs_before_expected_increase():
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

    base = calculate_dish_doc(
        dish,
        person_qty=100,
    )

    base_row = base["rows"][0]

    factor = (
        CateringProductionPlan
        ._adjustment_factor(
            base_row[
                "base_demand_qty"
            ],
            "Add Qty",
            50,
        )
    )

    result = calculate_dish_doc(
        dish,
        person_qty=100,
        demand_factor=factor,
    )

    row = result["rows"][0]

    # Base 100 + 50 adjustment = 150.
    assert (
        row["base_demand_qty"]
        == 150
    )

    # Expected Increase is then 20% of 150.
    assert (
        row["increase_qty"]
        == 30
    )

    assert (
        row["effective_demand_qty"]
        == 180
    )


def test_nasi_main_driver_quantity_adjustment():
    dish = {
        "name": "Nasi Putih",
        "dish_name": "Nasi Putih",
        "production_mode": "Batch Cook",
        "recipe_method": (
            "Main Material Output"
        ),
        "default_workstation": (
            "Rice Steamer"
        ),
        "workstation_load_qty": 20,
        "output_uom": "Chafing Dish",
        "output_full_units_only": 1,
        "materials": [
            {
                "material_item": "RICE",
                "material_name": (
                    "Jasmine Rice"
                ),
                "material_role": (
                    "Main Driver"
                ),
                "qty": 0.1,
                "uom": "Kg",
                "for_qty": 1,
                "for_uom": "Person",
                "qty_per_output": 2.5,
                "include_in_purchase": 1,
                "purchase_uom": "Bag",
                "purchase_pack_qty": 40,
                "purchase_pack_content_uom": (
                    "Kg"
                ),
                "purchase_rounding": (
                    "Round Up"
                ),
                "include_in_warehouse_issue": 1,
                "issue_uom": "Kg",
                "issue_rounding": "Exact",
            },
            {
                "material_item": "WATER",
                "material_name": "Water",
                "material_role": "Dependent",
                "qty": 0.2,
                "uom": "Litre",
                "for_qty": 1,
                "for_uom": "Person",
                "qty_per_output": 5,
                "include_in_purchase": 0,
                "include_in_warehouse_issue": 0,
            },
        ],
    }

    base = calculate_dish_doc(
        dish,
        person_qty=1000,
    )

    rice = base["rows"][0]

    assert (
        rice["base_demand_qty"]
        == 100
    )

    # Add 50 Kg of rice demand.
    factor = (
        CateringProductionPlan
        ._adjustment_factor(
            rice["base_demand_qty"],
            "Add Qty",
            50,
        )
    )

    assert factor == 1.5

    adjusted = calculate_dish_doc(
        dish,
        person_qty=1000,
        demand_factor=factor,
    )

    rice = adjusted["rows"][0]

    assert (
        rice["base_demand_qty"]
        == 150
    )

    # 150 / 40 => 4 whole purchase Bags.
    assert (
        rice["purchase_qty"]
        == 4
    )

    # Warehouse issue remains exact Kg.
    assert (
        rice["issue_qty"]
        == 150
    )

    # 150 / 2.5 = 60 Chafing Dish.
    assert (
        adjusted["output_qty"]
        == 60
    )

    # 60 / 20 = 3 Rice Steamer runs.
    assert (
        adjusted["runs"]
        == 3
    )


def test_main_driver_is_primary_adjustment_row():
    calculation = {
        "rows": [
            {
                "material_role": (
                    "Dependent"
                ),
                "base_demand_qty": 200,
                "demand_uom": "Litre",
            },
            {
                "material_role": (
                    "Main Driver"
                ),
                "base_demand_qty": 100,
                "demand_uom": "Kg",
            },
        ]
    }

    row = (
        CateringProductionPlan
        ._primary_demand_row(
            calculation
        )
    )

    assert (
        row["material_role"]
        == "Main Driver"
    )

    assert (
        row["demand_uom"]
        == "Kg"
    )


def test_negative_add_cannot_go_below_zero():
    factor = (
        CateringProductionPlan
        ._adjustment_factor(
            100,
            "Add Qty",
            -150,
        )
    )

    assert factor == 0


def test_negative_override_rejected():
    try:
        (
            CateringProductionPlan
            ._adjustment_factor(
                100,
                "Override",
                -1,
            )
        )
    except Exception:
        return

    raise AssertionError(
        "Negative Override must fail."
    )
