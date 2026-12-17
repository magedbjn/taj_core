"""Keep transaction Brand separate from the tracked Item master in v16."""
from collections import defaultdict
from contextlib import contextmanager

import frappe
from frappe import _

from .rules import brand


class PurchaseBrandMixin:
    @contextmanager
    def _taj_preserve_purchase_brands(self):
        values = []
        for row in self.get("items") or []:
            if row.get("item_code") and frappe.get_cached_value(
                "Item", row.item_code, "taj_brand_tracking"
            ):
                values.append((row, row.item_code, row.get("brand")))
        try:
            yield
        finally:
            for row, item_code, value in values:
                if row.get("item_code") == item_code:
                    row.brand = value

    def _validate_links(self, *args, **kwargs):
        # Standard PR fetch_from can restore Item.brand during Link validation.
        with self._taj_preserve_purchase_brands():
            return super()._validate_links(*args, **kwargs)

    def set_missing_item_details(self, *args, **kwargs):
        # ERPNext accounts_controller.force_item_fields includes brand.
        with self._taj_preserve_purchase_brands():
            return super().set_missing_item_details(*args, **kwargs)

    def on_submit(self):
        # Native SerialBatchCreation makes Batch inside stock posting and passes
        # voucher type/name, not the source row. Never guess across mixed brands.
        if self.doctype not in ("Purchase Receipt", "Purchase Invoice") or (
            self.doctype == "Purchase Invoice" and not self.get("update_stock")
        ) or self.get("is_return"):
            return super().on_submit()
        brands = defaultdict(set)
        for row in self.get("items") or []:
            if row.get("item_code") and frappe.get_cached_value(
                "Item", row.item_code, "taj_brand_tracking"
            ):
                brands[row.item_code].add(brand(row.get("brand")))
        previous = frappe.flags.get("taj_purchase_batch_context")
        frappe.flags.taj_purchase_batch_context = (self.doctype, self.name, dict(brands))
        try:
            return super().on_submit()
        finally:
            frappe.flags.taj_purchase_batch_context = previous


def set_new_batch_brand(doc, field):
    if not doc.is_new() or brand(doc.get(field)):
        return
    context = frappe.flags.get("taj_purchase_batch_context")
    if not context or (doc.get("reference_doctype"), doc.get("reference_name")) != context[:2]:
        return
    values = context[2].get(doc.item, set())
    if len(values) != 1 or not next(iter(values), None):
        frappe.throw(_("Item {0}: automatic Batch creation cannot identify one actual Brand. Select separate verified Batches for each Brand row.").format(doc.item))
    doc.set(field, next(iter(values)))
