"""Read-only Catering schema and reference checks for bench execute."""
import json
from pathlib import Path

import frappe


def definitions():
    root = Path(__file__).resolve().parents[1] / "doctype"
    result = {}
    for path in sorted(root.glob("catering_*/*.json")):
        if path.stem == path.parent.name:
            data = json.loads(path.read_text(encoding="utf-8"))
            result[data["name"]] = data
    return result


def inspect_schema(docs):
    errors, children, links = [], set(), 0
    fields = {name: {f["fieldname"]: f for f in doc["fields"]} for name, doc in docs.items()}
    for name, doc in docs.items():
        names = [f["fieldname"] for f in doc["fields"]]
        if len(names) != len(set(names)) or sorted(names) != sorted(doc.get("field_order", names)):
            errors.append(f"{name}: duplicate field or invalid field order")
        for field in doc["fields"]:
            if field.get("fetch_from"):
                link, _, column = field["fetch_from"].partition(".")
                target_doc = fields[name].get(link, {}).get("options")
                if not target_doc or (target_doc in fields and column not in fields[target_doc]):
                    errors.append(f"{name}.{field['fieldname']}: invalid fetch source {field['fetch_from']}")
            kind, target = field["fieldtype"], field.get("options") or ""
            if name == "Catering Workstation" and field["fieldname"] == "workstation":
                if kind != "Data" or target or field.get("link_filters"):
                    errors.append("Catering Workstation requires an independent name")
            elif field["fieldname"] in ("default_workstation", "workstation"):
                if kind != "Link" or target != "Catering Workstation":
                    errors.append(f"{name}: invalid catering station link")
            if target == "Workstation":
                errors.append(f"{name}: external workstation link")
            if kind not in ("Link", "Table", "Table MultiSelect"):
                continue
            links += 1
            key = name + "." + field["fieldname"]
            if not target or (target.startswith("Catering ") and target not in docs):
                errors.append(f"{key}: missing target {target}")
            if kind != "Link":
                children.add(target)
                if not docs.get(target, {}).get("istable"):
                    errors.append(f"{key}: invalid child table {target}")
    return dict(doctypes=len(docs), fields=sum(len(d["fields"]) for d in docs.values()),
                links_and_tables=links, errors=errors,
                unreferenced_children=sorted(n for n, d in docs.items() if d.get("istable") and n not in children))


def run():
    frappe.only_for("System Manager")
    docs = definitions()
    result = inspect_schema(docs)
    errors = result["errors"]
    for name, doc in docs.items():
        if not frappe.db.exists("DocType", name) or not frappe.db.table_exists(name):
            errors.append(f"{name}: missing DocType or table")
            continue
        meta = frappe.get_meta(name)
        for live_field in meta.fields:
            if live_field.fieldtype == "Link" and live_field.options == "Workstation":
                errors.append(f"{name}.{live_field.fieldname}: external workstation link")
        columns = set(frappe.db.get_table_columns(name))
        valid = set(meta.get_valid_columns())
        for field in doc["fields"]:
            key, kind = field["fieldname"], field["fieldtype"]
            live = meta.get_field(key)
            label = name + "." + key
            if not live or live.fieldtype != kind:
                errors.append(f"{label}: missing or changed field type")
                continue
            if key in valid and key not in columns:
                errors.append(f"{label}: missing column")
                continue
            if kind not in ("Link", "Table", "Table MultiSelect"):
                continue
            target = field["options"]
            if live.options != target or not frappe.db.table_exists(target):
                errors.append(f"{label}: expected {target}")
                continue
            source, dest = frappe.qb.DocType(name), frappe.qb.DocType(target)
            if name == target:
                dest = dest.as_("linked_target")
            if kind == "Link":
                q = (frappe.qb.from_(source).left_join(dest).on(source[key] == dest.name)
                     .where((source[key] != "") & dest.name.isnull()).select(source.name))
            else:
                q = (frappe.qb.from_(dest).left_join(source).on(dest.parent == source.name)
                     .where((dest.parenttype == name) & (dest.parentfield == key) & source.name.isnull())
                     .select(dest.name))
            if q.limit(1).run():
                errors.append(f"{label}: orphan reference")
    if frappe.db.table_exists("Catering Workstation") and not errors:
        from taj_core.catering.doctype.catering_workstation.catering_workstation import get_capacity
        result["disabled_stations"] = []
        for row in frappe.get_list("Catering Workstation", fields=["name", "disabled", "capacity_qty", "capacity_uom"], limit_page_length=0):
            if row.disabled:
                result["disabled_stations"].append(row.name)
            elif row.capacity_qty or row.capacity_uom:
                try:
                    get_capacity(row.name)
                except frappe.ValidationError as exc:
                    errors.append(str(exc))
    result["status"] = "FAIL" if errors else ("REVIEW" if result.get("disabled_stations") else "PASS")
    return result
