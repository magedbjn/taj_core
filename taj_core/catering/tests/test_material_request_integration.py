from unittest.mock import patch

import frappe

from taj_core.catering.doctype.catering_production_plan.catering_production_plan import (
    CateringProductionPlan,
)


def _item():
    return frappe._dict(
        name="RAW-0000317",
        item_name="Jasmine Rice",
        stock_uom="Kg",
        purchase_uom="Bag (40k)",
        is_purchase_item=1,
        uoms=[
            frappe._dict(
                uom="Bag (40k)",
                conversion_factor=40,
            ),
            frappe._dict(
                uom="Kg",
                conversion_factor=1,
            ),
            frappe._dict(
                uom="Carton",
                conversion_factor=2,
            ),
        ],
    )


def test_material_request_exact_item_uom():
    uom, factor = (
        CateringProductionPlan
        ._resolve_material_request_uom(
            _item(),
            "Kg",
        )
    )

    assert uom == "Kg"
    assert factor == 1


def test_material_request_maps_catering_bag_to_item_purchase_uom():
    uom, factor = (
        CateringProductionPlan
        ._resolve_material_request_uom(
            _item(),
            "Bag",
            40,
            "Kg",
        )
    )

    assert uom == "Bag (40k)"
    assert factor == 40


def test_material_request_prefers_default_purchase_uom():
    item = _item()

    item.uoms.append(
        frappe._dict(
            uom="Other 40 Kg Pack",
            conversion_factor=40,
        )
    )

    uom, factor = (
        CateringProductionPlan
        ._resolve_material_request_uom(
            item,
            "Bag",
            40,
            "Kg",
        )
    )

    assert uom == "Bag (40k)"
    assert factor == 40


def test_material_request_aggregates_after_purchase_rounding():
    plan = (
        CateringProductionPlan
        .__new__(
            CateringProductionPlan
        )
    )

    plan.items = [
        frappe._dict(
            idx=1,
            row_kind="Ingredient",
            dish="NASI",
            item_code="RAW-0000317",
            purchase_qty=4,
            purchase_uom="Bag",
        ),
        frappe._dict(
            idx=2,
            row_kind="Ingredient",
            dish="NASI",
            item_code="RAW-0000317",
            purchase_qty=5,
            purchase_uom="Bag",
        ),
    ]

    with patch(
        "frappe.get_doc",
        return_value=_item(),
    ), patch.object(
        CateringProductionPlan,
        "_purchase_pack_spec",
        return_value=(40, "Kg"),
    ):
        rows = (
            plan
            ._build_material_request_items()
        )

    assert len(rows) == 1
    assert rows[0]["item_code"] == "RAW-0000317"
    assert rows[0]["qty"] == 9
    assert rows[0]["uom"] == "Bag (40k)"
    assert rows[0]["conversion_factor"] == 40
    assert rows[0]["stock_uom"] == "Kg"


def test_material_request_rejects_purchase_without_item():
    plan = (
        CateringProductionPlan
        .__new__(
            CateringProductionPlan
        )
    )

    plan.items = [
        frappe._dict(
            idx=1,
            row_kind="Direct Item",
            dish="READY",
            item_code=None,
            purchase_qty=10,
            purchase_uom="Pouch",
        )
    ]

    failed = False

    try:
        plan._build_material_request_items()
    except frappe.ValidationError:
        failed = True

    assert failed



def test_material_request_uses_title_for_plan_tracking():
    plan = (
        CateringProductionPlan
        .__new__(
            CateringProductionPlan
        )
    )

    plan.name = "CTG-PP-26-9999"

    assert (
        plan._material_request_title()
        == "Catering Purchase | CTG-PP-26-9999"
    )

    with patch(
        "frappe.db.get_value",
        return_value="MAT-MR-TEST",
    ) as get_value:
        result = (
            plan
            ._get_active_material_request()
        )

    assert result == "MAT-MR-TEST"

    args = get_value.call_args.args

    assert args[0] == "Material Request"
    assert args[1]["title"] == (
        "Catering Purchase | CTG-PP-26-9999"
    )
    assert (
        args[1]["material_request_type"]
        == "Purchase"
    )
    assert "reference" not in args[1]


def _guard_reject(uom, qty, content_uom):
    try:
        CateringProductionPlan._resolve_material_request_uom(
            _item(), uom, qty, content_uom
        )
    except frappe.ValidationError:
        return

    raise AssertionError("Invalid conversion accepted")


def test_purchase_guard_exact_match():
    assert CateringProductionPlan._resolve_material_request_uom(
        _item(), "Bag (40k)", 40, "Kg"
    ) == ("Bag (40k)", 40)


def test_purchase_guard_mismatch():
    _guard_reject("Bag (40k)", 32, "Kg")


def test_purchase_guard_negative():
    _guard_reject("Bag", -40, "Kg")


def test_purchase_guard_zero():
    _guard_reject("Bag", 0, "Kg")


def test_purchase_guard_unknown_uom():
    _guard_reject("Bag", 40, "Unknown UOM")


def test_purchase_guard_infinity():
    _guard_reject("Bag", float("inf"), "Kg")


def test_purchase_guard_nan():
    _guard_reject("Bag", float("nan"), "Kg")


def test_purchase_guard_missing_uom():
    _guard_reject("Bag (40k)", 40, None)


def test_purchase_guard_alias():
    assert CateringProductionPlan._resolve_material_request_uom(
        _item(), "Bag", 40, "Kg"
    ) == ("Bag (40k)", 40)
