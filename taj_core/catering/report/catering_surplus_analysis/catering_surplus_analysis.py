import frappe
from frappe import _
from taj_core.catering.report.catering_season_summary.catering_season_summary import execute as summary


def analyze(row):
    required = row.get('effective_demand_qty')
    returned = row.get('operational_return')
    result = dict(row)
    result['return_status'] = 'Not recorded' if returned is None else ('Approximate' if row.get('approximate') else 'Recorded; completeness unknown')
    # Required quantity is a planning baseline, not actual issued stock.
    if required is not None and required > 0 and returned is not None:
        result['return_vs_required_pct'] = 100 * returned / required
    return result


def execute(filters=None):
    columns, rows, message = summary(filters)
    columns += [dict(fieldname='return_status', label=_('Return Evidence'), fieldtype='Data', width=240),
                dict(fieldname='return_vs_required_pct', label=_('Recorded Return / Planned Required (%)'), fieldtype='Percent', width=230)]
    return columns, [analyze(row) for row in rows], _('This is a planning comparison, not actual surplus or consumption. No rate reduction is justified by this report alone. ') + message
