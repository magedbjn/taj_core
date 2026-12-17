
from collections import defaultdict
from datetime import date
from math import isclose

import frappe
from frappe import _
from frappe.utils import flt, getdate
from frappe.www.printview import validate_print

SECTIONS = {"breakfast", "lunch", "dinner", "accessories"}
EXCLUDED = {"PCK-0000015", "PCK-0000014", "PCK-0062"}
FORMATS = {"BOM": "TAJ Menu A5 BOM", "Work Order": "TAJ Menu A5 Work Order"}


def fail(message):
    frappe.throw(_(message))


def checked_doc(doctype, name):
    doc = frappe.get_doc(doctype, name)
    doc.check_permission("read")
    return doc


def _linked_work_order_docs(doc, doctype):
    """Read only submitted records linked to the authorized Work Order."""
    if doc.doctype != "Work Order":
        fail("Invalid Work Order print source.")

    filters = {"docstatus": 1}

    if doctype in ("Stock Entry", "Pick List"):
        filters["work_order"] = doc.name
    elif doctype == "Stock Reservation Entry":
        filters["voucher_type"] = "Work Order"
        filters["voucher_no"] = doc.name
    else:
        fail("Unsupported production evidence.")

    records = []

    for name in frappe.get_all(
        doctype, filters=filters, pluck="name"
    ):
        record = frappe.get_doc(doctype, name)

        if any(
            record.get(field) != value
            for field, value in filters.items()
        ):
            fail("Linked production record has changed.")

        records.append(record)

    return records


def source(doctype, name):
    if doctype not in FORMATS:
        fail("Unsupported Menu A5 document.")
    doc = checked_doc(doctype, name)
    doc.check_permission("print")
    validate_print(doc)
    if doc.docstatus == 2:
        fail("Cancelled documents cannot be used for Menu A5.")
    return doc


def normalize_rows(rows, output_qty, qty_field, get_item):
    if flt(output_qty) <= 0:
        fail("Production quantity must be positive.")
    result = []
    for row in rows:
        item = get_item(row.item_code)
        op = (row.get("operation") or "").strip().lower()
        qty = flt(row.get(qty_field)) / flt(output_qty)
        if qty <= 0:
            fail("Menu A5 contains an invalid component quantity.")
        visible = row.item_code not in EXCLUDED and op in SECTIONS
        if not visible and row.item_code not in EXCLUDED and item.item_group != "Packaging":
            fail("A component is not assigned to a Menu A5 operation. Review the composition.")
        result.append(frappe._dict(
            item_code=row.item_code,
            operation=op,
            qty=qty,
            visible=visible,
            item=item
        ))
    if not any(r.visible for r in result):
        fail("This document does not contain Menu A5 meal operations.")
    return result


def quantity_matches(a, b):
    return isclose(flt(a), flt(b), rel_tol=1e-6, abs_tol=0.00001)


def weight_grams(item):
    weight = flt(item.weight_per_unit)
    unit = (item.weight_uom or "").strip().lower()
    if weight <= 0:
        return None
    if unit in ("gram", "g", "grams"):
        return weight
    if unit in ("kg", "kilogram", "kilograms"):
        return weight * 1000
    if unit in ("mg", "milligram", "milligrams"):
        return weight / 1000
    return None


def batch_lines(row, get_bundle, qty):
    if row.get("serial_and_batch_bundle"):
        bundle = get_bundle(row.serial_and_batch_bundle)
        if bundle.docstatus == 2 or bundle.item_code != row.item_code:
            fail("Invalid Serial and Batch Bundle.")
        return [
            (r.batch_no, abs(flt(r.qty)))
            for r in bundle.entries
            if r.batch_no and flt(r.qty)
        ]
    if row.get("batch_no"):
        return [(row.batch_no, abs(flt(qty)))]
    return []


def manufacture_rows(entry):
    return [
        r for r in entry.get("items")
        if r.s_warehouse
        and not r.get("is_finished_item")
        and not r.get("is_scrap_item")
        and flt(r.transfer_qty) > 0
    ]


def actual_composition(planned, entry, get_item):
    output_qty = flt(entry.fg_completed_qty)
    if output_qty <= 0:
        fail("The Manufacture entry has no finished quantity.")

    expected = defaultdict(float)
    for r in planned:
        expected[r.item_code] += r.qty * output_qty

    actual = defaultdict(lambda: defaultdict(float))
    for r in manufacture_rows(entry):
        actual[r.get("original_item") or r.item_code][r.item_code] += flt(r.transfer_qty)

    if set(actual) != set(expected):
        fail("Manufacture components differ from the planned recipe.")

    replacements = {}

    for original, by_item in actual.items():
        if len(by_item) != 1 or not quantity_matches(
            sum(by_item.values()), expected[original]
        ):
            fail("Mixed substitutions or consumption quantities require review.")

        replacement = next(iter(by_item))

        if get_item(original).stock_uom != get_item(replacement).stock_uom:
            fail("Alternative item has a different stock UOM.")

        replacements[original] = replacement

    return [
        frappe._dict(
            r,
            item_code=replacements[r.item_code],
            item=get_item(replacements[r.item_code])
        )
        for r in planned
    ]


def expiry_evidence(rows, sources, get_batch, basis_qty):
    needed = defaultdict(float)

    for r in rows:
        needed[r.item_code] += r.qty * basis_qty

    expiry_required = {
        r.item_code for r in rows if r.item.has_expiry_date
    }

    known = []
    missing = []

    for code, required in needed.items():
        covered = 0
        dates = []

        for allocations in sources:
            valid_qty = 0

            for batch_no, qty in allocations.get(code, {}).items():
                if qty <= 0:
                    continue

                batch = get_batch(batch_no)

                if batch.item != code:
                    fail("Batch item does not match the allocated item.")

                if batch.expiry_date:
                    dates.append(getdate(batch.expiry_date))
                    valid_qty += qty

            covered = max(covered, valid_qty)

            if quantity_matches(valid_qty, required) or valid_qty > required:
                break

        known.extend(dates)

        if (
            code in expiry_required
            and covered < required
            and not quantity_matches(covered, required)
        ):
            missing.append(code)

    return min(known).isoformat() if known else None, missing


def allocation_map(rows, get_bundle, qty_field, sign=1):
    result = defaultdict(lambda: defaultdict(float))
    for r in rows:
        for batch_no, qty in batch_lines(r, get_bundle, r.get(qty_field)):
            result[r.item_code][batch_no] += sign * qty
    return result


def merge_allocations(target, incoming):
    for code, batches in incoming.items():
        for batch_no, qty in batches.items():
            target[code][batch_no] += qty


def get_data(doc, manufacture=None):
    items, batches, bundles = {}, {}, {}

    def cached(cache, doctype, name):
        if name not in cache:
            # Read metadata referenced by the authorized print source.
            cache[name] = frappe.get_doc(doctype, name)
        return cache[name]

    def item(name):
        return cached(items, "Item", name)

    def batch(name):
        return cached(batches, "Batch", name)

    def bundle(name):
        return cached(bundles, "Serial and Batch Bundle", name)

    options, sources = [], []
    basis_qty = 1
    mode = "BOM"

    if doc.doctype == "BOM":
        if manufacture:
            fail("A Manufacture entry is not valid for BOM printing.")

        rows = normalize_rows(
            doc.get("items"), doc.quantity, "stock_qty", item
        )
        final_item = item(doc.item)

    else:
        rows = normalize_rows(
            doc.required_items, doc.qty, "required_qty", item
        )
        final_item = item(doc.production_item)
        basis_qty = flt(doc.qty)
        mode = "Work Order - planned"

        if doc.use_multi_level_bom:
            bom = frappe.get_doc("BOM", doc.bom_no)
            top = {
                r.item_code for r in bom.get("items")
                if (r.get("operation") or "").strip().lower() in SECTIONS
                and r.item_code not in EXCLUDED
            }
            if top != {r.item_code for r in rows if r.visible}:
                fail("Multi-Level BOM changes the packed products. Review composition.")

        entries = _linked_work_order_docs(doc, "Stock Entry")

        manufactured = [
            e for e in entries
            if e.purpose == "Manufacture" and not e.get("is_return")
        ]

        options = [
            {"name": e.name, "qty": e.fg_completed_qty}
            for e in manufactured
        ]

        if manufacture:
            selected = next(
                (e for e in manufactured if e.name == manufacture),
                None
            )

            if not selected:
                fail("Select a submitted Manufacture entry linked to this Work Order.")

            rows = actual_composition(rows, selected, item)
            basis_qty = flt(selected.fg_completed_qty)

            sources = [
                allocation_map(
                    manufacture_rows(selected), bundle, "transfer_qty"
                )
            ]

            mode = "Manufacture"

        elif manufactured:
            return frappe._dict(options=options, needs_manufacture=True)

        else:
            if any(
                e.purpose == "Material Consumption for Manufacture"
                for e in entries
            ):
                fail("Separate consumption entries require a reconciled Manufacture entry.")

            transfer = defaultdict(lambda: defaultdict(float))

            for e in entries:
                if e.purpose != "Material Transfer for Manufacture":
                    continue

                raw = [
                    r for r in e.get("items")
                    if r.s_warehouse and not r.get("is_finished_item")
                ]

                if any(
                    r.get("original_item") and r.original_item != r.item_code
                    for r in raw
                ):
                    fail("Alternative item transferred. Confirm actual composition through Manufacture.")

                merge_allocations(
                    transfer,
                    allocation_map(
                        raw, bundle, "transfer_qty",
                        -1 if e.get("is_return") else 1
                    )
                )

            sources.append(transfer)

            reservation = defaultdict(lambda: defaultdict(float))

            for res in _linked_work_order_docs(
                doc, "Stock Reservation Entry"
            ):
                if (
                    res.status in ("Cancelled", "Closed", "Delivered")
                    or res.reservation_based_on != "Serial and Batch"
                ):
                    continue

                for r in res.sb_entries:
                    if r.batch_no:
                        reservation[res.item_code][r.batch_no] += max(
                            0, flt(r.qty) - flt(r.get("delivered_qty"))
                        )

            sources.append(reservation)

            picked = defaultdict(lambda: defaultdict(float))

            for pick in _linked_work_order_docs(doc, "Pick List"):
                if pick.status in ("Cancelled", "Completed"):
                    continue

                merge_allocations(
                    picked,
                    allocation_map(
                        [
                            r for r in pick.locations
                            if flt(r.stock_qty) > 0
                            and flt(r.picked_qty) >= flt(r.stock_qty)
                        ],
                        bundle, "stock_qty"
                    )
                )

            sources.append(picked)
            mode = "Work Order - allocated/planned"

    expiry, missing = expiry_evidence(rows, sources, batch, basis_qty)

    printable = []

    for r in rows:
        if not r.visible:
            continue

        printable.append(frappe._dict(
            item_code=r.item_code,
            operation=r.operation,
            qty=r.qty,
            item_name=r.item.item_name,
            item_name_arabic=r.item.get("item_name_arabic") or "",
            weight=weight_grams(r.item),
            calories=r.item.get("taj_calories_per_unit")
        ))

    return frappe._dict(
        options=options,
        needs_manufacture=False,
        rows=printable,
        expiry=expiry,
        missing=missing,
        mode=mode,
        production_item=final_item.name,
        item_name=final_item.item_name,
        item_name_arabic=final_item.get("item_name_arabic") or "",
        company_logo=frappe.db.get_value(
            "Company", doc.company, "company_logo"
        ) or ""
    )


def validate_expiry(value, limit):
    try:
        chosen = date.fromisoformat(value)
    except (TypeError, ValueError):
        fail("Enter a valid expiry date.")

    if limit and chosen > date.fromisoformat(limit):
        fail("Expiry cannot exceed the earliest known allocated batch expiry.")

    return chosen.strftime("%d-%m-%Y")


@frappe.whitelist()
def get_print_options(doctype, name, manufacture=None):
    data = get_data(source(doctype, name), manufacture)

    return {
        k: data.get(k)
        for k in ("expiry", "options", "needs_manufacture", "mode")
    }


def get_menu_a5_context(doc):
    saved = source(doc.doctype, doc.name)

    data = get_data(
        saved,
        frappe.form_dict.get("taj_menu_manufacture")
    )

    if data.needs_manufacture:
        if len(data.options) == 1:
            data = get_data(saved, data.options[0]["name"])
        else:
            fail("Select a Manufacture entry from Taj > Menu A5.")

    expiry = frappe.form_dict.get("taj_menu_expiry")

    data.expiry_text = (
        validate_expiry(expiry, data.expiry)
        if expiry else ""
    )

    return data
