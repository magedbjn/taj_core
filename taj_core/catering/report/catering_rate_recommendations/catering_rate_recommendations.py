import frappe
from frappe import _
from taj_core.catering.services.rate_evidence import recommend


def execute(filters=None):
    frappe.only_for('System Manager')
    season = (filters or {}).get('season')
    if not season:
        frappe.throw(_('Select a season.'))
    target = frappe.get_doc('Catering Season', season)
    target.check_permission('read')
    if not target.end_date or not target.season_type:
        frappe.throw(_('Season type and end date are required.'))
    seasons = frappe.get_list('Catering Season', filters={'season_type': target.season_type, 'end_date': ['<=', target.end_date]}, pluck='name', limit_page_length=0)
    records = frappe.get_list('Catering Season Evidence', filters={'season': ['in', seasons], 'docstatus': 1}, fields=['item', 'uom', 'season', 'exposures', 'issued_qty', 'returned_qty', 'returns_complete', 'shortage_status', 'approximate'], limit_page_length=0)
    groups = {}
    for record in records:
        groups.setdefault((record.item, record.uom), []).append(record)
    rows = [dict(item=item, uom=uom, **recommend(evidence)) for (item, uom), evidence in sorted(groups.items())]
    columns = [dict(fieldname=f, label=_(label), fieldtype=t, width=w) for f,label,t,w in [('item','Item','Data',180),('uom','Stock UOM','Data',100),('season_count','Seasons','Int',90),('recommended_rate','Estimated Rate / Exposure','Float',190),('confidence','Confidence','Data',120),('reason','Reason','Data',420)]]
    return columns, rows, _('Verified aggregate evidence only. Estimated usage is not actual consumption. No master rate is changed.')
