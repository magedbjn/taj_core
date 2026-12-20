from taj_core.catering.services.calculation_engine import (
    calculate_dish_doc,
)


def test_main_material_output_recalculates():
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

    result = calculate_dish_doc(
        dish,
        person_qty=1000,
        demand_factor=1.2,
    )

    assert result["output_qty"] == 48
    assert result["runs"] == 3

    rice = result["rows"][0]

    assert rice["base_demand_qty"] == 120
    assert rice["production_qty"] == 120
    assert rice["purchase_qty"] == 3
    assert rice["issue_qty"] == 120


def test_total_recipe_load_recalculates():
    dish = {
        "name": "Rendang",
        "dish_name": "Rendang",
        "production_mode": "Batch Cook",
        "recipe_method": (
            "Total Recipe Load"
        ),
        "default_workstation": "Kettle",
        "workstation_load_qty": 100,
        "workstation_load_uom": "Kg",
        "output_uom": "Chafing Dish",
        "output_container_capacity_qty": 10,
        "output_container_capacity_uom": "Kg",
        "output_full_units_only": 1,
        "materials": [
            {
                "material_item": "CHICKEN",
                "material_name": "Chicken",
                "material_role": (
                    "Main Driver"
                ),
                "qty": 0.2,
                "uom": "Kg",
                "for_qty": 1,
                "for_uom": "Person",
                "include_in_purchase": 1,
                "purchase_uom": "Kg",
                "purchase_rounding": "Exact",
                "include_in_warehouse_issue": 1,
                "issue_uom": "Kg",
                "issue_rounding": "Exact",
            },
            {
                "material_item": "SAUCE",
                "material_name": "Sauce",
                "material_role": "Dependent",
                "qty": 0.1,
                "uom": "Kg",
                "for_qty": 1,
                "for_uom": "Person",
                "include_in_purchase": 1,
                "purchase_uom": "Kg",
                "purchase_rounding": "Exact",
                "include_in_warehouse_issue": 1,
                "issue_uom": "Kg",
                "issue_rounding": "Exact",
            },
        ],
    }

    result = calculate_dish_doc(
        dish,
        person_qty=100,
        demand_factor=2,
    )

    assert result["recipe_total_load"] == 60
    assert result["runs"] == 1
    assert result["output_qty"] == 6

    chicken, sauce = result["rows"]

    assert chicken["production_qty"] == 40
    assert sauce["production_qty"] == 20
    assert chicken["purchase_qty"] == 40
    assert chicken["issue_qty"] == 40


def test_full_batch_recalculates():
    dish = {
        "name": "Kabsa",
        "dish_name": "Kabsa",
        "production_mode": "Batch Cook",
        "recipe_method": "Full Batch",
        "default_workstation": "Kettle",
        "materials": [
            {
                "material_item": "RICE",
                "material_name": "Rice",
                "material_role": (
                    "Main Driver"
                ),
                "calculation_basis": (
                    "Per Person"
                ),
                "qty": 0.2,
                "uom": "Kg",
                "for_qty": 1,
                "for_uom": "Person",
                "full_batch_qty": 25,
                "full_batch_uom": "Kg",
                "include_in_purchase": 1,
                "purchase_uom": "Kg",
                "purchase_rounding": "Exact",
                "include_in_warehouse_issue": 1,
                "issue_uom": "Kg",
                "issue_rounding": "Exact",
            },
            {
                "material_item": "WATER",
                "material_name": "Water",
                "material_role": "Dependent",
                "calculation_basis": (
                    "Per Full Batch"
                ),
                "qty": 6,
                "uom": "Litre",
                "include_in_purchase": 0,
                "include_in_warehouse_issue": 0,
            },
        ],
    }

    result = calculate_dish_doc(
        dish,
        person_qty=100,
        demand_factor=2,
    )

    assert result["runs"] == 2

    rice, water = result["rows"]

    assert rice["production_qty"] == 50
    assert rice["purchase_qty"] == 50
    assert rice["issue_qty"] == 50
    assert water["production_qty"] == 12
