from taj_core.catering.services.calculation_engine import (
    _operational_pack_result,
    apply_expected_increase,
    calculate_dish_doc,
    package_result,
    ratio_qty,
    round_qty,
)


def test_ratio_by_persons():
    assert ratio_qty(70, 1, 1) == 70
    assert ratio_qty(1000, 1, 5) == 200


def test_expected_increase_is_separate():
    effective, increase = apply_expected_increase(70, 70)
    assert effective == 119
    assert increase == 49


def test_purchase_round_up():
    r = package_result(119, "Piece", "Carton", 360, "Piece", "Round Up")
    assert r["qty"] == 1
    assert r["base_equivalent"] == 360


def test_issue_trays_exact():
    r = package_result(120, "Piece", "Tray", 30, "Piece", "Round Up")
    assert r["qty"] == 4


def test_rounding_helpers():
    assert round_qty(2.1, "Round Up") == 3
    assert round_qty(2.9, "Round Down") == 2
    assert round_qty(2.9, "Exact") == 2.9
    assert round_qty(2.1, "Half Round") == 2.5
    assert round_qty(2.5, "Half Round") == 2.5
    assert round_qty(2.51, "Half Round") == 3.0
    assert round_qty(1.49, "Nearest Whole") == 1
    assert round_qty(1.50, "Nearest Whole") == 2


def test_pouch_basket_operational_display():
    r = _operational_pack_result(184.68, "Pouch", "Basket", 32, "Pouch", "Nearest Whole")
    assert r["qty"] == 185
    assert r["uom"] == "Pouch"
    assert r["base_equivalent"] == 185
    assert abs(r["difference_qty"] - 0.32) < 1e-8
    assert r["delta_qty"] == -7
    assert r["display"] == "6 Basket -7 Pouch"

    small = _operational_pack_result(7.8, "Pouch", "Basket", 32, "Pouch", "Nearest Whole")
    assert small["qty"] == 8
    assert small["uom"] == "Pouch"
    assert small["display"] == "8 Pouch"


def test_chicken_rendang_historical_parity():
    dish = {
        "name": "Chicken Rendang",
        "dish_name": "Chicken Rendang",
        "production_mode": "Batch Cook",
        "batch_policy": "Partial Batch Allowed",
        "expected_increase_percent": 0,
        "default_workstation": "Kettle",
        "workstation_load_qty": 300,
        "workstation_load_uom": "Kg",
        "output_uom": "Chafing Dish",
        "output_container_capacity_qty": 7,
        "output_container_capacity_uom": "Kg",
        "output_full_units_only": 1,
        "materials": [
            {
                "material_item": "RAW-0000336",
                "material_name": "Chicken&bone, cut into 12 pieces",
                "material_role": "Main Driver",
                "calculation_basis": "Per Person",
                "qty": 0.144,
                "uom": "Kg",
                "for_qty": 1,
                "for_uom": "Person",
                "include_in_purchase": 1,
                "purchase_uom": "Carton",
                "purchase_pack_qty": 14,
                "purchase_pack_content_uom": "Kg",
                "purchase_rounding": "Nearest Whole",
                "include_in_warehouse_issue": 1,
                "issue_uom": "Carton",
                "issue_conversion_qty": 14,
                "issue_conversion_uom": "Kg",
                "issue_rounding": "Nearest Whole",
            },
            {
                "material_item": "FG0197P",
                "material_name": "TH Rendang Sauce",
                "material_role": "Dependent",
                "calculation_basis": "Per Person",
                "qty": 0.060,
                "uom": "Pouch",
                "for_qty": 1,
                "for_uom": "Person",
                "include_in_purchase": 0,
                "include_in_warehouse_issue": 1,
                "issue_uom": "Basket",
                "issue_conversion_qty": 32,
                "issue_conversion_uom": "Pouch",
                "issue_rounding": "Nearest Whole",
            },
        ],
    }

    # Historical mixed-unit calculation must not
    # be accepted without an explicit conversion.
    try:
        calculate_dish_doc(dish, 3078)
    except ValueError as exc:
        assert "verified load conversion" in str(exc)
    else:
        raise AssertionError("Unverified mixed load accepted")

    # Synthetic conversion for software regression only.
    # This is NOT a verified Rendang Sauce master-data factor.
    dish["materials"][1]["recipe_load_conversion_factor"] = 1
    dish["materials"][1]["recipe_load_conversion_uom"] = "Kg"

    result = calculate_dish_doc(dish, 3078)
    assert result["runs"] == 3
    assert result["output_qty"] == 90

    chicken, sauce = result["rows"]
    assert chicken["purchase_display"] == "32 Carton"
    assert chicken["issue_display"] == "32 Carton"
    # Actual capacity-safe full and partial cycles supersede the legacy average.
    assert result["persons_per_run"] == 1466
    assert chicken["batch_display"] == "211.104 Kg"
    assert sauce["issue_display"] == "5 Basket + 25 Pouch"
    assert sauce["batch_display"] == "2 Basket + 24 Pouch"
    assert result["cycle_materials"][1]["quantities"] == [88, 88, 9]


def test_nasi_putih_main_material_output_parity():
    dish = {
        "name": "Nasi Putih",
        "dish_name": "Nasi Putih",
        "production_mode": "Batch Cook",
        "recipe_method": "Main Material Output",
        "default_workstation": "Rice Steamer",
        "workstation_load_qty": 20,
        "output_uom": "Chafing Dish",
        "output_full_units_only": 1,
        "materials": [
            {
                "material_item": "RAW-0000317",
                "material_name": "Jasmine Rice",
                "material_role": "Main Driver",
                "qty": 0.106,
                "uom": "Kg",
                "for_qty": 1,
                "for_uom": "Person",
                "qty_per_output": 2.5,
                "include_in_purchase": 0,
                "include_in_warehouse_issue": 0,
            },
            {
                "material_item": "RAW-0000046",
                "material_name": "Tap Water",
                "material_role": "Dependent",
                "qty": 0.212,
                "uom": "Litre",
                "for_qty": 1,
                "for_uom": "Person",
                "qty_per_output": 5,
                "include_in_purchase": 0,
                "include_in_warehouse_issue": 0,
            },
        ],
    }
    result = calculate_dish_doc(dish, 3078)
    assert result["output_qty"] == 131
    assert result["runs"] == 7
    rice, water = result["rows"]
    assert rice["batch_display"] == "2.5 Kg"
    assert water["batch_display"] == "5 Litre"
    assert rice["production_qty"] == 327.5
    assert water["production_qty"] == 655


def test_kabsa_full_batch_without_forced_output():
    dish = {
        "name": "Kabsa",
        "dish_name": "Kabsa",
        "production_mode": "Batch Cook",
        "recipe_method": "Full Batch",
        "default_workstation": "Kettle",
        "output_uom": "Chafing Dish",
        "materials": [
            {
                "material_item": "RAW-0000317",
                "material_name": "Jasmine Rice",
                "material_role": "Main Driver",
                "calculation_basis": "Per Person",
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
                "material_item": "RAW-0000046",
                "material_name": "Tap Water",
                "material_role": "Dependent",
                "calculation_basis": "Per Full Batch",
                "qty": 6,
                "uom": "Litre",
                "include_in_purchase": 0,
                "include_in_warehouse_issue": 0,
            },
        ],
    }
    result = calculate_dish_doc(dish, 100)
    assert result["runs"] == 1
    assert result["output_qty"] is None
    rice, water = result["rows"]
    assert rice["production_qty"] == 25
    assert water["production_qty"] == 6


def test_boiled_eggs_simple_cook_steam():
    dish = {
        "name": "Boiled Eggs",
        "dish_name": "Boiled Eggs",
        "production_mode": "Cook / Steam",
        "serving_qty": 1,
        "serving_uom": "Piece",
        "serving_for_qty": 1,
        "serving_for_uom": "Person",
        "expected_increase_percent": 70,
        "purchase_required": 1,
        "purchase_uom": "Carton",
        "purchase_pack_qty": 360,
        "purchase_pack_content_uom": "Piece",
        "purchase_rounding": "Round Up",
        "issue_required": 1,
        "issue_uom": "Tray",
        "issue_conversion_qty": 30,
        "issue_conversion_uom": "Piece",
        "issue_rounding": "Round Up",
        "output_uom": "Chafing Dish",
        "output_container_capacity_qty": 60,
        "output_container_capacity_uom": "Piece",
        "output_full_units_only": 1,
        "default_workstation": "Rice Steamer",
        "workstation_load_qty": 20,
        "workstation_load_uom": "Chafing Dish",
    }
    result = calculate_dish_doc(dish, 70)
    row = result["rows"][0]
    assert row["production_qty"] == 120
    assert row["purchase_qty"] == 1
    assert row["issue_qty"] == 4
    assert result["runs"] == 1
    assert result["output_qty"] == 2


def test_cucumber_preparation_output_rounding():
    dish = {
        "name": "Cucumbers Prepared",
        "dish_name": "Cucumbers Prepared",
        "production_mode": "Preparation Only",
        "serving_qty": 0.2,
        "serving_uom": "Kg",
        "serving_for_qty": 1,
        "serving_for_uom": "Person",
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
    result = calculate_dish_doc(dish, 1000)
    assert result["output_qty"] == 58
    assert result["rows"][0]["production_qty"] == 203


def test_ready_pouch_heat_reheat():
    dish = {
        "name": "TH Ayam Masak Lemak",
        "dish_name": "TH Ayam Masak Lemak",
        "production_mode": "Heat / Reheat",
        "serving_qty": 1,
        "serving_uom": "Pouch",
        "serving_for_qty": 1,
        "serving_for_uom": "Person",
        "expected_increase_percent": 20,
        "purchase_required": 0,
        "issue_required": 1,
        "issue_uom": "Basket",
        "issue_conversion_qty": 56,
        "issue_conversion_uom": "Pouch",
        "issue_rounding": "Round Up",
        "handling_uom": "Basket",
        "handling_content_qty": 56,
        "handling_content_uom": "Pouch",
        "input_qtyuom_same_as_output": 1,
        "default_workstation": "Rice Steamer",
        "workstation_load_qty": 12,
        "workstation_load_uom": "Basket",
    }
    result = calculate_dish_doc(dish, 100)
    assert result["output_qty"] == 3
    assert result["runs"] == 1


def test_packaging_purchase_issue_separation():
    from taj_core.catering.services.calculation_engine import (
        package_result,
        _operational_pack_result,
    )

    cases = [
        (0, 0, 0, "0 Pouch"),
        (7.8, 1, 8, "8 Pouch"),
        (15, 1, 15, "15 Pouch"),
        (16, 1, 16, "1 Basket -16 Pouch"),
        (30, 1, 30, "1 Basket -2 Pouch"),
        (32, 1, 32, "1 Basket"),
        (35, 2, 35, "1 Basket +3 Pouch"),
        (35.2, 2, 36, "1 Basket +4 Pouch"),
        (184.68, 6, 185, "6 Basket -7 Pouch"),
    ]

    for qty, baskets, pouches, display in cases:
        purchase = package_result(
            qty, "Pouch", "Basket",
            32, "Pouch", "Round Up"
        )

        issue = _operational_pack_result(
            qty, "Pouch", "Basket",
            32, "Pouch", "Nearest Whole"
        )

        assert purchase["complete"]
        assert issue["complete"]
        assert purchase["qty"] == baskets
        assert purchase["uom"] == "Basket"
        assert purchase["base_equivalent"] >= qty
        assert issue["qty"] == pouches
        assert issue["uom"] == "Pouch"
        assert issue["base_equivalent"] == pouches
        assert issue["display"] == display


def test_packaging_basket_rule_not_applied_to_carton():
    from taj_core.catering.services.calculation_engine import (
        _operational_pack_result,
    )

    result = _operational_pack_result(
        30, "Pouch", "Carton",
        32, "Pouch", "Nearest Whole"
    )

    assert result["qty"] == 1
    assert result["uom"] == "Carton"
    assert result["base_equivalent"] == 32
    assert result["display"] == "1 Carton"


def test_packaging_missing_conversion():
    from taj_core.catering.services.calculation_engine import (
        _operational_pack_result,
    )

    result = _operational_pack_result(
        30, "Pouch", "Basket",
        0, "Pouch", "Nearest Whole"
    )

    assert not result["complete"]
    assert result["qty"] is None


def _load_conversion_fixture():
    return {
        "name": "Load Conversion Unit Test",
        "production_mode": "Batch Cook",
        "recipe_method": "Total Recipe Load",
        "batch_policy": "Partial Batch Allowed",
        "default_workstation": "Kettle",
        "workstation_load_qty": 15,
        "workstation_load_uom": "Kg",
        "output_uom": "Chafing Dish",
        "output_container_capacity_qty": 5,
        "output_container_capacity_uom": "Kg",
        "output_full_units_only": 1,
        "materials": [
            {
                "material_item": "M1",
                "material_role": "Main Driver",
                "qty": 0.1,
                "uom": "Kg",
                "for_qty": 1,
                "for_uom": "Person",
            },
            {
                "material_item": "M2",
                "material_role": "Dependent",
                "qty": 0.1,
                "uom": "Pouch",
                "for_qty": 1,
                "for_uom": "Person",
                "recipe_load_conversion_factor": 2,
                "recipe_load_conversion_uom": "Kg",
            },
        ],
    }


def _assert_load_rejected(dish):
    try:
        calculate_dish_doc(dish, 100)
    except ValueError:
        return
    raise AssertionError("Invalid recipe load accepted")


def test_recipe_load_explicit_conversion():
    dish = _load_conversion_fixture()
    result = calculate_dish_doc(dish, 100)

    assert result["recipe_total_load"] == 30
    assert result["runs"] == 2
    assert result["output_qty"] == 6


def test_recipe_load_missing_conversion():
    dish = _load_conversion_fixture()
    dish["materials"][1].pop(
        "recipe_load_conversion_factor"
    )
    _assert_load_rejected(dish)


def test_recipe_load_invalid_conversion():
    for factor in (
        0, -1, float("inf"), float("nan")
    ):
        dish = _load_conversion_fixture()
        dish["materials"][1][
            "recipe_load_conversion_factor"
        ] = factor
        _assert_load_rejected(dish)


def test_recipe_load_wrong_conversion_uom():
    dish = _load_conversion_fixture()
    dish["materials"][1][
        "recipe_load_conversion_uom"
    ] = "Litre"
    _assert_load_rejected(dish)


def test_recipe_load_missing_workstation_uom():
    dish = _load_conversion_fixture()
    dish.pop("workstation_load_uom")
    _assert_load_rejected(dish)


def test_recipe_load_wrong_output_capacity_uom():
    dish = _load_conversion_fixture()
    dish["output_container_capacity_uom"] = "Litre"
    _assert_load_rejected(dish)


def test_recipe_load_same_unit():
    dish = _load_conversion_fixture()
    dish["materials"][1]["uom"] = "Kg"

    result = calculate_dish_doc(dish, 100)

    assert result["recipe_total_load"] == 20
    assert result["runs"] == 2
    assert result["output_qty"] == 4



def test_direct_and_material_pouch_issue_preserve_stock_quantity():
    from taj_core.catering.services.calculation_engine import _dish_packaging, _material_packaging
    rule = dict(purchase_uom="Basket", purchase_pack_qty=32,
                purchase_pack_content_uom="Pouch", purchase_rounding="Round Up",
                issue_uom="Basket", issue_conversion_qty=32,
                issue_conversion_uom="Pouch", issue_rounding="Nearest Whole")
    for fn in (_dish_packaging, _material_packaging):
        purchase, issue = fn(rule, 184.68, "Pouch")
        assert purchase["qty"] == 6 and purchase["uom"] == "Basket"
        assert issue["qty"] == 185 and issue["uom"] == "Pouch"
        assert issue["display"] == "6 Basket -7 Pouch"
        assert fn(rule, 0, "Pouch")[1]["qty"] == 0


def test_non_basket_issue_unchanged():
    from taj_core.catering.services.calculation_engine import _issue_pack_result
    assert _issue_pack_result(35, "Piece", "Carton", 24, "Piece", "Round Up") == package_result(35, "Piece", "Carton", 24, "Piece", "Round Up")


def test_partial_output_is_not_forced_to_full_container():
    for mode in ("Preparation Only", "Cook / Steam", "Heat / Reheat"):
        dish = dict(production_mode=mode, serving_qty=1, serving_uom="Kg",
                    output_uom="Tray", output_container_capacity_qty=10,
                    output_container_capacity_uom="Kg", output_full_units_only=0)
        result = calculate_dish_doc(dish, 15)
        assert result["output_qty"] == 1.5
        assert result["rows"][0]["production_qty"] == 15
        dish["output_full_units_only"] = 1
        result = calculate_dish_doc(dish, 15)
        assert result["output_qty"] == 2
        assert result["rows"][0]["production_qty"] == 20


def test_profile_material_pouch_issue():
    from taj_core.catering.services.calculation_engine import _material_packaging
    purchase, issue = _material_packaging(dict(issue_uom="Basket", issue_content_qty=32,
        issue_content_uom="Pouch", include_in_purchase=0), 184.68, "Pouch", prefix="profile")
    assert purchase["qty"] == 0
    assert issue["qty"] == 185 and issue["uom"] == "Pouch"
