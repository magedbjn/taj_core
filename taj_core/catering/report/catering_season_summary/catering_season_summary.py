import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
    season = (filters or {}).get('season')
    if not season:
        frappe.throw(_('Select a season.'))
    frappe.get_doc('Catering Season', season).check_permission('read')
    # Restrict this cross-document report to the same role as its definition.
    frappe.only_for('System Manager')
    totals = {}

    def add(item, uom, field, qty):
        if not item or not uom:
            return
        row = totals.setdefault((item, uom), {'item': item, 'uom': uom})
        row[field] = row.get(field, 0) + flt(qty)

    plans = frappe.get_list('Catering Production Plan', filters={
        'season': season, 'docstatus': ['<', 2], 'calculation_status': ['in', ['Calculated', 'Reviewed']]},
        pluck='name', limit_page_length=0)
    for name in plans:
        doc = frappe.get_doc('Catering Production Plan', name)
        doc.check_permission('read')
        for row in doc.items:
            if row.row_kind not in ('Direct Item', 'Ingredient'):
                continue
            for field, uom in [('base_demand_qty', 'demand_uom'),
                               ('increase_qty', 'demand_uom'),
                               ('effective_demand_qty', 'demand_uom'),
                               ('purchase_qty', 'purchase_uom'),
                               ('issue_qty', 'issue_uom')]:
                add(row.item_code, row.get(uom), field, row.get(field))
    returns = frappe.get_list('Catering Season Return', filters={'season': season, 'docstatus': 1},
                              pluck='name', limit_page_length=0)
    for name in returns:
        doc = frappe.get_doc('Catering Season Return', name)
        doc.check_permission('read')
        for row in doc.items:
            field = {'Operational Return': 'operational_return', 'Unissued Stock': 'unissued_stock',
                     'Waste or Damage': 'waste'}.get(row.return_type)
            if field:
                add(row.item, row.stock_uom, field, row.stock_qty)
                if doc.approximate and (row.item, row.stock_uom) in totals:
                    totals[(row.item, row.stock_uom)]['approximate'] = 1
    columns = [dict(fieldname='item', label=_('Item'), fieldtype='Link', options='Item', width=180),
               dict(fieldname='uom', label=_('UOM'), fieldtype='Link', options='UOM', width=90)]
    for field, label in [('base_demand_qty', 'Base Demand'), ('increase_qty', 'Expected Increase'),
                         ('effective_demand_qty', 'Required'), ('purchase_qty', 'Planned Purchase (Not Actual)'),
                         ('issue_qty', 'Planned Issue (Not Actual)'), ('operational_return', 'Recorded Operational Return'),
                         ('unissued_stock', 'Recorded Unissued Stock'), ('waste', 'Recorded Waste')]:
        columns.append(dict(fieldname=field, label=_(label), fieldtype='Float', width=150))
    columns.append(dict(fieldname='approximate', label=_('Approximate Return'), fieldtype='Check', width=120))
    return columns, [totals[k] for k in sorted(totals)], _('Only explicitly linked plans and submitted returns are included. Units are not combined. Missing returns are not zero. Planned quantities are not actual stock movements.')
