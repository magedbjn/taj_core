"""Read-only warehouse requirements; not a stock transaction or cooking approval."""
from decimal import Decimal as D, ROUND_CEILING
from collections import defaultdict
import frappe
from taj_core.catering.services.purchase_requirements import positive, factors


def issue_quantity(amount, factor, whole):
    q = amount / positive(factor, 'issue conversion')
    return q.to_integral_value(rounding=ROUND_CEILING) if whole else q


def resolve_issue_unit(default, explicit, factors, content_qty, content_uom, purchase_uom, stock_uom, recipe_uom):
    # Historical labels are not conversion factors or mandatory packaging.
    if explicit:
        unit = explicit
    elif default in ('Carton', 'Bag'):
        unit = purchase_uom or stock_uom
    else:
        unit = default or recipe_uom or stock_uom
    if unit not in factors:
        raise ValueError('Missing issue conversion: '+str(unit))
    return unit


@frappe.whitelist()
def preview(contexts, issue_units=None):
    if isinstance(contexts, str): contexts = frappe.parse_json(contexts)
    if isinstance(issue_units, str): issue_units = frappe.parse_json(issue_units)
    issue_units = issue_units or {}
    if not isinstance(contexts, list) or not contexts: frappe.throw('Select service contexts')
    seen = set(); blockers = []; totals = defaultdict(D); items = {}; trace = []
    from taj_core.catering.services.menu_validation import require_menu
    for menu_name in dict.fromkeys(c["menu"] for c in contexts):
        require_menu(menu_name)
    for c in contexts:
        key = (c['menu'], c['period'], c['meal'], c.get('location') or '')
        if key in seen: frappe.throw('Duplicate context')
        seen.add(key)
        persons = positive(c['persons'], 'persons')
        if persons != persons.to_integral_value(): frappe.throw('Persons must be whole')
        menu = frappe.get_doc('Catering Menu', key[0]); menu.check_permission('read')
        scope = [r for r in menu.dish_lines if r.service_period == key[1] and r.meal_type == key[2]]
        if not key[3] and any(r.get('service_location') for r in scope):
            blockers.append([key, 'Explicit location required']); continue
        lines = [r for r in scope if not r.get('service_location') or r.service_location == key[3]]
        if not lines: blockers.append([key, 'No matching lines'])
        for line in lines:
            if not line.dish:
                blockers.append([line.name, 'Unlinked dish']); continue
            dish = frappe.get_doc('Catering Dish', line.dish); dish.check_permission('read')
            if dish.production_mode == 'Batch Cook':
                rows = [(r.material_item,r.uom,r.qty,r.for_qty,r.for_uom,r.calculation_basis,r.include_in_warehouse_issue,r.issue_uom,r.issue_rounding,r.get('issue_conversion_qty'),r.get('issue_conversion_uom')) for r in dish.materials]
            else:
                rows = [(dish.item_code,line.serving_uom or dish.serving_uom,line.serving_qty or dish.serving_qty,line.serving_for_qty or dish.serving_for_qty,line.serving_for_uom or dish.serving_for_uom,'Per Person',dish.issue_required,dish.get('issue_uom'),dish.get('issue_rounding'),dish.get('issue_conversion_qty'),dish.get('issue_conversion_uom'))]
            for code,uom,qty,base,bu,basis,enabled,default,rounding,content_qty,content_uom in rows:
                if not enabled: continue
                try:
                    if basis != 'Per Person' or bu != 'Person': raise ValueError('Unsupported rate basis')
                    if code not in items:
                        item = frappe.get_doc('Item',code); item.check_permission('read'); items[code]=(item,factors(item))
                    item,f=items[code]
                    if item.disabled: raise ValueError('Disabled item')
                    unit=resolve_issue_unit(default,issue_units.get(code),f,content_qty,content_uom,item.purchase_uom,item.stock_uom,uom)
                    increase=D(str(dish.expected_increase_percent or 0))
                    if not increase.is_finite() or increase<0: raise ValueError('Invalid increase')
                    amount=persons*positive(qty,'rate')/positive(base,'basis')*(1+increase/100)*f[uom]
                    # Preserve explicit rounding; alternative packs require whole units only when configured.
                    if rounding not in (None,'','Exact','Round Up'): raise ValueError('Unsupported issue rounding: '+str(rounding))
                    whole=bool(frappe.db.get_value('UOM',unit,'must_be_whole_number')) or (not issue_units.get(code) and default not in ('Carton', 'Bag') and unit==(default or uom) and rounding=='Round Up')
                    totals[(key,code,unit,whole)]+=amount
                    trace.append(dict(context=key,line=line.name,item=code,required_stock_qty=str(amount)))
                except (ValueError,KeyError,ArithmeticError) as e: blockers.append([line.name,code,str(e)])
    result=[]
    for (key,code,unit,whole),amount in sorted(totals.items()):
        item,f=items[code]; q=issue_quantity(amount,f[unit],whole)
        result.append(dict(context=key,item_code=code,stock_uom=item.stock_uom,required_stock_qty=str(amount),issue_uom=unit,conversion_factor=str(f[unit]),issue_qty=str(q),surplus_stock_qty=str(q*f[unit]-amount)))
    return dict(status='BLOCKED' if blockers else 'PREVIEW_ONLY',rows=result,blockers=blockers,trace=trace,production_approved=False,stock_transaction_created=False)
