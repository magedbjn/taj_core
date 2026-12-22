frappe.ui.form.on("Catering Menu Line Role", {
    setup(frm) {
        frm.set_query("default_row_type", () => ({
            filters: { is_active: 1 }
        }));
    }
});
