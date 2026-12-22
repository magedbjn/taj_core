import frappe
import math
from frappe.utils import flt
from html import escape


def problems(menu):
    errors=[]
    cache={}
    def walk(doc, path, ancestors):
        key=(doc.doctype,doc.name)
        if key in ancestors:
            errors.append(path+' : circular reference'); return
        if doc.get('disabled') or doc.get('docstatus')==2:
            errors.append(path+' : disabled or cancelled '+str(doc.name))
        if doc.doctype in ('Catering Dish', 'Catering Production Profile', 'Catering Meal Package') and not doc.get('is_active'):
            errors.append(path+' : inactive '+str(doc.name))
        if doc.doctype=='Catering Menu Dish Line' and not (doc.get('dish') or doc.get('meal_package')):
            errors.append(path+' : unlinked dish '+str(doc.get('notes') or ''))
        if doc.doctype == 'Catering Menu Dish Line':
            if doc.get('dish') and doc.get('meal_package'):
                errors.append(path+' : choose Dish or Meal Package, not both')
            for fieldname, target, status_field, expected in (
                ('service_period', 'Catering Service Period', 'disabled', 0),
                ('meal_type', 'Catering Meal Type', 'is_active', 1),
                ('service_location', 'Catering Location', 'is_active', 1),
                ('service_location', 'Catering Location', 'is_service_location', 1),
            ):
                value = doc.get(fieldname)
                if value and frappe.db.get_value(target, value, status_field) != expected:
                    errors.append(path+' : invalid '+fieldname+' '+value)
            for fieldname in ('serving_qty', 'serving_for_qty'):
                value = flt(doc.get(fieldname))
                if not math.isfinite(value) or value < 0:
                    errors.append(path+' : invalid '+fieldname)
        for field in doc.meta.fields:
            value=doc.get(field.fieldname)
            if field.fieldtype=='Table':
                for row in value or []:
                    context=' / '.join(str(row.get(k)) for k in ('service_period','meal_type','section','service_location') if row.get(k))
                    walk(row,path+' / '+field.fieldname+' #'+str(row.idx)+' '+context,ancestors|{key})
            elif field.fieldtype=='Link' and value:
                if doc.doctype == 'Catering Production Profile' and field.fieldname == 'dish':
                    continue  # Ownership back-reference, not a recipe dependency.
                target=field.options
                if target!='Item' and target not in ('Catering Dish','Catering Meal Package','Catering Production Profile','Catering Preparation Method','Catering Menu Accessory'):
                    continue
                ref=(target,value)
                if ref not in cache:
                    cache[ref]=frappe.get_doc(*ref) if frappe.db.exists(*ref) else None
                linked=cache[ref]
                if linked is None:
                    errors.append(path+' : missing '+target+' '+value)
                elif target=='Item':
                    if linked.disabled:
                        errors.append(path+' : disabled Item '+value+' — '+str(linked.item_name))
                else:
                    walk(linked,path+' / '+value,ancestors|{key})
    walk(menu,str(menu.name),set())
    return list(dict.fromkeys(errors))


def require_menu(menu):
    if isinstance(menu,str):
        menu=frappe.get_doc('Catering Menu',menu)
    menu.check_permission('read')
    errors=problems(menu)
    if errors:
        frappe.throw('<br>'.join(escape(x) for x in errors),title='Menu Validation Failed — correct a new Menu version')


@frappe.whitelist()
def validate_menu(menu):
    doc=frappe.get_doc('Catering Menu',menu)
    doc.check_permission('read')
    return {'menu':menu,'errors':problems(doc)}
