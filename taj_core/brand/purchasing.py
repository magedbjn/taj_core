"""Preserve purchasing Brand values around ERPNext v16's native item refresh.

The Item master deliberately has no Brand for tracked Items. Native
set_missing_item_details treats Brand as a forced Item field, so preserve
the transaction's own value without changing the core controller or its
behavior for ordinary Items.
"""
import frappe


class PurchaseBrandMixin:
    def set_missing_item_details(self, *args, **kwargs):
        saved = []
        for row in self.get("items") or []:
            if row.get("item_code") and frappe.get_cached_value(
                "Item", row.item_code, "taj_brand_tracking"
            ):
                saved.append((row, row.item_code, row.get("brand")))
        result = super().set_missing_item_details(*args, **kwargs)
        for row, item_code, value in saved:
            if row.get("item_code") == item_code:
                row.brand = value
        return result
