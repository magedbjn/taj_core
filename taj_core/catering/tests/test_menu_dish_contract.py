import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _doctype_json(*parts):
    path = ROOT / "doctype"

    for part in parts:
        path = path / part

    return json.loads(path.read_text())


def _fields(doc):
    return {
        field.get("fieldname"): field
        for field in doc.get("fields", [])
        if field.get("fieldname")
    }


def test_menu_preserves_legacy_items_and_has_dish_lines():
    menu = _doctype_json(
        "catering_menu",
        "catering_menu.json",
    )
    fields = _fields(menu)

    assert fields["items"]["fieldtype"] == "Table"
    assert fields["items"]["options"] == "Catering Menu Item"

    assert fields["dish_lines"]["fieldtype"] == "Table"
    assert (
        fields["dish_lines"]["options"]
        == "Catering Menu Dish Line"
    )


def test_menu_dish_line_uses_new_model_links():
    line = _doctype_json(
        "catering_menu_dish_line",
        "catering_menu_dish_line.json",
    )
    fields = _fields(line)

    assert fields["service_period"]["fieldtype"] == "Link"
    assert (
        fields["service_period"]["options"]
        == "Catering Service Period"
    )

    assert fields["meal_type"]["fieldtype"] == "Link"
    assert fields["meal_type"]["options"] == "Catering Meal Type"

    assert fields["dish"]["fieldtype"] == "Link"
    assert fields["dish"]["options"] == "Catering Dish"

    assert fields["meal_package"]["fieldtype"] == "Link"
    assert (
        fields["meal_package"]["options"]
        == "Catering Meal Package"
    )


def test_menu_calculation_reads_dish_lines():
    engine = (
        ROOT
        / "services"
        / "calculation_engine.py"
    ).read_text()

    assert 'menu.get("dish_lines")' in engine



def test_menu_dish_line_fetch_fields_exist_on_dish():
    line = _doctype_json(
        "catering_menu_dish_line",
        "catering_menu_dish_line.json",
    )

    dish = _doctype_json(
        "catering_dish",
        "catering_dish.json",
    )

    dish_fields = _fields(dish)

    for field in line.get("fields", []):
        fetch_from = field.get("fetch_from") or ""

        if not fetch_from.startswith("dish."):
            continue

        source_field = fetch_from.split(".", 1)[1]

        assert source_field in dish_fields, (
            f"{field.get('fieldname')} fetches "
            f"missing Catering Dish field "
            f"{source_field}"
        )
