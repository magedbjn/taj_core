// Copyright (c) 2026, Maged Bajandooh and contributors
// For license information, please see license.txt

frappe.ui.form.on("Catering Dish Type", {
    setup(frm) {
        frm.set_query("default_row_type", () => ({
            filters: { is_active: 1 }
        }));
    }
});
