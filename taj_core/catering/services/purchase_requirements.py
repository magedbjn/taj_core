"""Read-only purchase calculation for explicitly selected menu contexts.
Install as a service module; no database writes or production approval.
"""
from decimal import Decimal as D, ROUND_CEILING
from collections import defaultdict
import frappe


def positive(value, label):
    n = D(str(value or 0))
    if not n.is_finite() or n <= 0:
        raise ValueError('Invalid ' + label)
    return n


def factors(item):
    result = {}
    for row in item.uoms:
        if row.uom in result:
            raise ValueError('Duplicate UOM: ' + item.name)
        if item.name == 'FG0179P' and row.uom == 'Basket' and row.conversion_factor == 0:
            continue  # Approved Pouch policy; preserve invalid historical Item row.
        result[row.uom] = positive(row.conversion_factor, row.uom)
    if result.get(item.stock_uom, D(1)) != 1:
        raise ValueError('Invalid stock conversion: ' + item.name)
    result[item.stock_uom] = D(1)
    return result


def item_uom_ratio(item, base_uom, target_uom):
    """Quantity in base UOM contained in one target UOM."""
    conversions = factors(item)
    for unit in (base_uom, target_uom):
        if unit not in conversions:
            raise ValueError(f"Missing UOM conversion for {item.name}: {unit}")
    return conversions[target_uom] / conversions[base_uom]


def required_stock_quantity(persons, qty, base, increase_percent, factor):
    increase = D(str(increase_percent or 0))
    if not increase.is_finite() or increase < 0:
        raise ValueError('Invalid increase')
    return positive(persons, 'persons') * positive(qty, 'rate') / positive(base, 'basis') * (1 + increase / 100) * positive(factor, 'stock conversion')


def pack(stock_qty, factor, whole):
    qty = stock_qty / positive(factor, 'purchase factor')
    return qty.to_integral_value(rounding=ROUND_CEILING) if whole else qty


@frappe.whitelist()
def preview(contexts, purchase_units=None):
    """Explicit menu/period/meal/location/persons scopes; never creates MR.
    Location-specific rows and common rows are selected once per scope.
    """
    if isinstance(contexts, str): contexts = frappe.parse_json(contexts)
    if isinstance(purchase_units, str): purchase_units = frappe.parse_json(purchase_units)
    purchase_units = purchase_units or {}
    if not isinstance(contexts, list) or not contexts:
        frappe.throw('Select at least one service context')
    totals = defaultdict(D); items = {}; seen = set(); blockers = []; trace = []
    from taj_core.catering.services.menu_validation import require_menu
    from taj_core.catering.services.calculation_engine import menu_calculations, round_qty
    from taj_core.catering.services.consolidated_purchase import capture_purchase_rule
    rules = {}
    for menu_name in dict.fromkeys(c["menu"] for c in contexts):
        require_menu(menu_name)
    for c in contexts:
        key = (c['menu'], c['period'], c['meal'], c.get('location') or '')
        if key in seen: frappe.throw('Duplicate service context: ' + str(key))
        seen.add(key)
        persons = positive(c['persons'], 'persons')
        if persons != persons.to_integral_value(): frappe.throw('Persons must be whole')
        menu = frappe.get_doc('Catering Menu', key[0]); menu.check_permission('read')
        if not key[1] or not key[2]:
            blockers.append([key, "Period and meal are required"])
            continue
        matched = False
        try:
            for line, calc in menu_calculations(menu, persons, key[1], key[2], key[3]):
                matched = True
                for row in calc["rows"]:
                    if not row.get("purchase_required"):
                        continue
                    code = row["item_code"]
                    if not row.get("purchase_uom") or row.get("purchase_qty") is None:
                        raise ValueError(f"Incomplete purchase calculation for {code}")
                    if code not in items:
                        item = frappe.get_doc("Item", code)
                        item.check_permission("read")
                        items[code] = item, factors(item)
                    item, conversions = items[code]
                    if item.disabled or not item.is_purchase_item:
                        raise ValueError(f"Not eligible for purchase: {code}")
                    rule = capture_purchase_rule(row)
                    rounding = ("Round Up" if frappe.db.get_value("UOM", rule["purchase_uom"], "must_be_whole_number")
                                else rule["rounding"])
                    if rules.setdefault(code, rounding) != rounding:
                        raise ValueError(f"Conflicting Purchase Rounding rules for {code}")
                    production = row.get("production_qty") or 0
                    use_production = production > 0 and row.get("production_uom")
                    unit = row["production_uom"] if use_production else row["demand_uom"]
                    qty = production if use_production else row["effective_demand_qty"]
                    amount = positive(qty, "requirement") * conversions[unit]
                    totals[code] += amount
                    trace.append(dict(context=key, line=line.name, item=code, stock_qty=str(amount)))
            if not matched:
                blockers.append([key, "No matching lines"])
        except (ValueError, KeyError, ArithmeticError) as exc:
            blockers.append([key, str(exc)])
    result = []
    for code,amount in sorted(totals.items()):
        item,f = items[code]; unit = item.purchase_uom or item.stock_uom
        if purchase_units.get(code) and purchase_units[code] != unit:
            blockers.append([code, 'Purchase UOM must match Item', unit]); continue
        if unit not in f:
            blockers.append([code,'Missing purchase conversion',unit]); continue
        raw = amount / f[unit]
        qty = raw if rules[code] == "Exact" else D(str(round_qty(raw, rules[code])))
        if qty * f[unit] < amount and amount - qty * f[unit] > D("1e-9"):
            blockers.append([code, "Purchase rounding does not cover the requirement"])
        result.append(dict(item_code=code,stock_uom=item.stock_uom,required_stock_qty=str(amount),purchase_uom=unit,conversion_factor=str(f[unit]),purchase_qty=str(qty),surplus_stock_qty=str(qty*f[unit]-amount)))
    return dict(status='BLOCKED' if blockers else 'PREVIEW_ONLY', blockers=blockers, rows=result, trace=trace, production_approved=False, material_request_created=False)


# Catering purchase request v1
@frappe.whitelist()
def create_purchase_request(contexts, purchase_units, company, warehouse, schedule_date, reviewed_rows):
    import json
    from frappe.utils import getdate, nowdate
    if frappe.request.method != 'POST':
        frappe.throw('POST required')
    frappe.has_permission('Material Request', 'create', throw=True)
    contexts = frappe.parse_json(contexts) if isinstance(contexts, str) else contexts
    reviewed_rows = frappe.parse_json(reviewed_rows) if isinstance(reviewed_rows, str) else reviewed_rows
    if not contexts or not company or not warehouse or not schedule_date:
        frappe.throw('Contexts, company, warehouse and required date are mandatory')
    if getdate(schedule_date) < getdate(nowdate()):
        frappe.throw('Required date cannot be in the past')
    wh = frappe.get_doc('Warehouse', warehouse)
    wh.check_permission('read')
    frappe.get_doc('Company', company).check_permission('read')
    if wh.company != company or wh.is_group or wh.disabled:
        frappe.throw('Select an active leaf warehouse belonging to the company')
    keys = sorted({(c['menu'], c['period'], c['meal'], c.get('location') or '') for c in contexts})
    for name in sorted({k[0] for k in keys}):
        frappe.get_doc('Catering Menu', name).check_permission('read')
        frappe.db.sql('SELECT name FROM `tabCatering Menu` WHERE name=%s FOR UPDATE', name)
    result = preview(contexts, purchase_units)
    if result['blockers'] or not result['rows']:
        frappe.throw('Purchase blocked or no purchasable items')
    if result['rows'] != reviewed_rows:
        frappe.throw('Requirements changed. Calculate and review again.')
    prefix = 'CATERING_PURCHASE_V1:'
    # Locking read sees committed requests even under repeatable read.
    existing = frappe.db.sql("SELECT name, remarks FROM `tabMaterial Request` WHERE docstatus < 2 AND company=%s AND remarks LIKE %s FOR UPDATE", (company, prefix+'%'), as_dict=True)
    for old in existing:
        meta = json.loads(old.remarks[len(prefix):])
        if set(map(tuple, meta['keys'])) & set(keys):
            frappe.throw('Overlapping active Catering purchase request: '+old.name)
    mr = frappe.new_doc('Material Request')
    mr.material_request_type = 'Purchase'
    mr.company = company
    mr.schedule_date = schedule_date
    mr.transaction_date = nowdate()
    mr.remarks = prefix + json.dumps(dict(keys=keys, contexts=contexts, rows=result['rows']), ensure_ascii=False, sort_keys=True)
    for row in result['rows']:
        mr.append('items', dict(item_code=row['item_code'], qty=float(row['purchase_qty']), uom=row['purchase_uom'], stock_uom=row['stock_uom'], conversion_factor=float(row['conversion_factor']), warehouse=warehouse, schedule_date=schedule_date))
    mr.insert()
    for actual, expected in zip(mr.items, result['rows']):
        if actual.item_code != expected['item_code'] or actual.uom != expected['purchase_uom'] or D(str(actual.conversion_factor)) != D(expected['conversion_factor']) or D(str(actual.qty))*D(str(actual.conversion_factor)) < D(expected['required_stock_qty']):
            frappe.throw('ERPNext changed purchase quantity or conversion; request rolled back')
    return dict(name=mr.name, docstatus=mr.docstatus)
