// Scoped to purchase item rows; no global metadata or new Custom Fields.
(() => {
    const sources = {
        "Purchase Order": [
            ["Material Request Item", "Material Request", "material_request_item", "material_request", false],
            ["Supplier Quotation Item", "Supplier Quotation", "supplier_quotation_item", "supplier_quotation", true],
        ],
        "Purchase Receipt": [
            ["Purchase Order Item", "Purchase Order", "purchase_order_item", "purchase_order", true],
            ["Purchase Receipt Item", "Purchase Receipt", "purchase_receipt_item", "@return_against", true],
        ],
        "Purchase Invoice": [
            ["Purchase Order Item", "Purchase Order", "po_detail", "purchase_order", true],
            ["Purchase Receipt Item", "Purchase Receipt", "pr_detail", "purchase_receipt", true],
        ],
        "Supplier Quotation": [
            ["Request for Quotation Item", "Request for Quotation", "request_for_quotation_item", "request_for_quotation", false],
        ],
    };
    // This same script is loaded once per parent DocType. Register each event
    // only once even when multiple purchasing forms have been opened.
    frappe.provide("taj_core.purchase_brand_registered");
    const registered = taj_core.purchase_brand_registered;
    const clean = value => String(value || "").trim();
    const signature = (frm, row) => JSON.stringify([frm.doc.name, frm.doc.docstatus,
        row.item_code, row.taj_required_brand, ...sources[frm.doctype].flatMap(s =>
            [row[s[2]], s[3] === "@return_against" ? frm.doc.return_against : row[s[3]]])]);

    function gridRow(frm, name) {
        return frm.fields_dict.items?.grid?.grid_rows_by_docname?.[name];
    }
    function cachedValue(frm, child, parent, filters, fields) {
        frm.__taj_purchase_brand_cache ||= new Map();
        const key = JSON.stringify([child, parent, filters, fields]);
        if (!frm.__taj_purchase_brand_cache.has(key)) {
            const promise = frappe.db.get_value(child, filters, fields, null, parent)
                .then(r => r.message || {})
                .catch(e => { frm.__taj_purchase_brand_cache?.delete(key); throw e; });
            frm.__taj_purchase_brand_cache.set(key, promise);
        }
        return frm.__taj_purchase_brand_cache.get(key);
    }
    function setUI(frm, row, tracked, locked) {
        const grid = gridRow(frm, row.name);
        if (!grid) return;
        // These are the native v16 defaults for ordinary items.
        grid.toggle_display("brand", tracked || frm.doctype === "Supplier Quotation");
        grid.toggle_editable("brand", frm.doc.docstatus === 0 &&
            (tracked ? !locked : frm.doctype === "Purchase Invoice"));
    }
    async function apply(frm, cdt, cdn) {
        const row = locals[cdt]?.[cdn];
        if (!row || row.parent !== frm.doc.name) return;
        const original = signature(frm, row);
        const stillCurrent = () => frm.doc && locals[cdt]?.[cdn] === row &&
            row.parent === frm.doc.name && signature(frm, row) === original;
        if (!row.item_code) { setUI(frm, row, false, true); return; }
        try {
            const item = await cachedValue(frm, "Item", null, row.item_code, "taj_brand_tracking");
            if (!stillCurrent()) return;
            if (!Number(item.taj_brand_tracking)) { setUI(frm, row, false, true); return; }
            setUI(frm, row, true, true); // lock while the upstream constraint is checked
            const expected = new Set([clean(row.taj_required_brand)].filter(Boolean));
            for (const [child, parent, link, parentLink, hasBrand] of sources[frm.doctype]) {
                if (!row[link]) continue;
                const parentName = parentLink === "@return_against" ? frm.doc.return_against : row[parentLink];
                if (!parentName) throw Error("Missing linked parent for " + link);
                const fields = ["name", "taj_required_brand", ...(hasBrand ? ["brand"] : [])];
                const source = await cachedValue(frm, child, parent,
                    {name: row[link], parent: parentName, item_code: row.item_code}, fields);
                if (!source.name) throw Error("Cannot read linked purchase row " + row[link]);
                for (const value of [source.taj_required_brand, source.brand]) {
                    if (clean(value)) expected.add(clean(value));
                }
            }
            if (!stillCurrent()) return;
            setUI(frm, row, true, expected.size > 0);
            // Do not overwrite a mismatch: server validation must reject it.
            if (frm.doc.docstatus === 0 && expected.size === 1 && !clean(row.brand)) {
                await frappe.model.set_value(cdt, cdn, "brand", [...expected][0]);
            }
        } catch (e) {
            if (stillCurrent()) setUI(frm, row, true, true);
            console.warn("Taj purchase Brand: cannot resolve row policy", e);
        }
    }
    for (const parent of Object.keys(sources)) {
        if (registered[parent]) continue;
        registered[parent] = true;
        const child = parent + " Item";
        frappe.ui.form.on(parent, {
            setup(frm) {
                $(frm.wrapper).off("grid-row-render.taj_purchase_brand").on("grid-row-render.taj_purchase_brand", (_e, grid) => {
                    if (grid.doc?.parentfield === "items") apply(frm, child, grid.doc.name);
                });
            },
            refresh(frm) {
                frm.__taj_purchase_brand_cache = new Map();
                for (const row of frm.doc.items || []) apply(frm, child, row.name);
            },
        });
        const events = {
            item_code: apply,
            form_render: apply,
            taj_required_brand: apply,
        };
        for (const [, , link] of sources[parent]) events[link] = apply;
        frappe.ui.form.on(child, events);
    }
})();
