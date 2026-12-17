import json
from pathlib import Path


ROOT = (
    Path(__file__).resolve()
    .parents[1]
)


def _doctype(name):
    path = (
        ROOT
        / "doctype"
        / name
        / f"{name}.json"
    )

    return json.loads(
        path.read_text()
    )


def test_center_clients_are_catering_owned():
    data = _doctype(
        "catering_center_client"
    )

    field = next(
        row
        for row in data["fields"]
        if row.get("fieldname")
        == "client"
    )

    assert (
        field["options"]
        == "Catering Client"
    )


def test_menu_has_year_and_version():
    data = _doctype(
        "catering_menu"
    )

    fields = {
        row.get("fieldname")
        for row in data["fields"]
    }

    assert "menu_year" in fields
    assert "version_no" in fields
    assert "previous_menu" in fields


def test_production_plan_tracks_material_request():
    data = _doctype(
        "catering_production_plan"
    )

    field = next(
        row
        for row in data["fields"]
        if row.get("fieldname")
        == "material_request"
    )

    assert (
        field["options"]
        == "Material Request"
    )


def test_operational_prints_are_display_only():
    paths = [
        ROOT
        / "print_format"
        / "catering_menu_sheet"
        / "catering_menu_sheet.json",

        ROOT
        / "print_format"
        / "catering_warehouse_issue_sheet"
        / "catering_warehouse_issue_sheet.json",

        ROOT
        / "print_format"
        / "catering_distribution_sheet"
        / "catering_distribution_sheet.json",
    ]

    forbidden = [
        "calculate_menu_plan",
        "calculate_dish_doc",
        "get_center_demand",
        "math.ceil",
        "round_qty",
    ]

    for path in paths:
        text = path.read_text()

        for token in forbidden:
            assert token not in text


def test_consolidated_purchase_service_exists():
    path = (
        ROOT
        / "services"
        / "consolidated_purchase.py"
    )

    text = path.read_text()

    assert (
        "build_consolidated_requirement"
        in text
    )

    assert (
        "create_consolidated_material_request"
        in text
    )
