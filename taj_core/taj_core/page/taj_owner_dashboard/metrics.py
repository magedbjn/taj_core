"""Owner-facing measures. Keep posting activity separate from outstanding work."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

FINISHED = {"Finished Goods", "Ready To Eat", "Ready To Cook"}


def period(today, preset, start=None, end=None):
    if preset == "custom":
        first, last = date.fromisoformat(start or ""), date.fromisoformat(end or "")
    elif preset in ("1", "3", "6", "year"):
        offset = today.month - 1 if preset == "year" else int(preset) - 1
        year, month = divmod(today.year * 12 + today.month - 1 - offset, 12)
        first, last = date(year, month + 1, 1), today
    else:
        raise ValueError
    if first > last or last > today or last - first > timedelta(days=730):
        raise ValueError
    return first, last


def kind(code, group, unit):
    if code.startswith("RP-") or group == "Ration Pack":
        return "pack"
    if group in FINISHED and unit == "Pouch":
        return "pouch"
    return "review" if code.startswith("FG") or group in FINISHED else "other"


def qty(value):
    return Decimal(str(value or 0))


def summarize(items, orders, lines, outputs, plans, rows, jobs, first, last, today):
    def label(code):
        item = items[code]
        return item.get("item_name_arabic") or item["item_name"] or code

    def ranked(bucket):
        return [[label(code), unit, float(n)] for (code, unit), n in
                sorted(bucket.items(), key=lambda x: (-x[1], x[0]))]

    current = {o["name"]: o for o in orders if o["status"] not in
               ("Completed", "Closed", "Cancelled", "To Bill") and
               (o["skip_delivery_note"] or qty(o["per_delivered"]) < 100)}
    new = {o["name"] for o in orders if first <= o["transaction_date"] <= last}
    requested = defaultdict(Decimal)
    pending = defaultdict(Decimal)
    produced = defaultdict(Decimal)
    review = set()
    for row in lines:
        key = row["item_code"], row["stock_uom"]
        if row["parent"] in new:
            requested[key] += qty(row["stock_qty"])
        if row["parent"] in current:
            if current[row["parent"]]["skip_delivery_note"]:
                continue
            balance = qty(row["stock_qty"]) - qty(row["delivered_qty"]) * qty(row["conversion_factor"])
            if balance > 0:
                pending[key] += balance
    for row in outputs:
        code, unit = row["item_code"], row["stock_uom"]
        category = kind(code, items[code]["item_group"], unit)
        if category == "pouch":
            produced[code, unit] += qty(row["transfer_qty"])
        elif category == "review":
            review.add(code)

    # Pool split batches only within one plan and one SKU.
    buckets = defaultdict(lambda: defaultdict(lambda: [Decimal(0), Decimal(0)]))
    starts, ends, incomplete = defaultdict(list), defaultdict(list), set()
    by_row = defaultdict(list)
    for job in jobs:
        by_row[job["production_plan_item"]].append(job)
    for row in rows:
        p, code = row["parent"], row["item_code"]
        category = kind(code, items[code]["item_group"], row["stock_uom"])
        if category == "review":
            review.add(code)
        if category != "pouch":
            continue
        pair = buckets[p][code]
        pair[0] += qty(row["planned_qty"])
        pair[1] += qty(row["produced_qty"])
        related = [w for w in by_row[row["name"]] if w["production_plan"] == p
                   and w["production_item"] == code and w["status"] not in ("Stopped", "Closed")]
        if not row["planned_start_date"] or sum(qty(w["qty"]) for w in related) < qty(row["planned_qty"]):
            incomplete.add(p)
        else:
            starts[p].append(row["planned_start_date"].date())
        for w in related:
            if not w["planned_end_date"]:
                incomplete.add(p)
            else:
                ends[p].append(w["planned_end_date"].date())

    summaries = []
    for plan in plans:
        p = plan["name"]
        if not buckets[p]:
            continue
        target = sum(x for x, _ in buckets[p].values())
        actual = sum(y for _, y in buckets[p].values())
        remaining = sum(max(x-y, 0) for x, y in buckets[p].values())
        a, b = min(starts[p], default=None), max(ends[p], default=None)
        known = p not in incomplete and a and b and b >= a
        summaries.append(dict(name=p, planned=float(target), actual=float(actual),
                              remaining=float(remaining), excess=float(actual+remaining-target),
                              start=str(a) if known else None, end=str(b) if known else None,
                              days=(b-a).days+1 if known else None,
                              late=(today-b).days if known and remaining and today > b else 0))
    summaries.sort(key=lambda p: (-p["late"], p["name"]))
    return dict(start=str(first), end=str(last), today=str(today), current=len(current),
                new=len(new), requested=ranked(requested), pending=ranked(pending),
                skip=sum(bool(o["skip_delivery_note"]) for o in current.values()),
                produced=float(sum(produced.values())), products=ranked(produced),
                plans=summaries, remaining=sum(p["remaining"] for p in summaries),
                review=sorted(review))
