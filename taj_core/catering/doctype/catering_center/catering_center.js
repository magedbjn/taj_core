frappe.ui.form.on("Catering Center", {
  refresh(frm) {
    frm.set_query("client", "clients", () => ({ filters: { disabled: 0 } }));
    frm.set_query("buffet", "buffets", () => ({ filters: { is_active: 1 } }));
    frm.set_query("location", "location_splits", () => ({ filters: { is_active: 1, is_service_location: 1 } }));
  }
});
