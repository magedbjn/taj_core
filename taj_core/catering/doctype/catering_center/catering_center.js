frappe.ui.form.on("Catering Center", {
  refresh(frm) {
    if (!frm.is_new()) {
      for (const mode of ["Kitchen", "Buffets", "Sites", "Warehouse", "Manager", "All"]) {
        frm.add_custom_button(__(mode), () => {
          const query = new URLSearchParams({center: frm.doc.name, mode});
          window.open("/api/method/taj_core.catering.services.print_center.download?" + query.toString(), "_blank", "noopener");
        }, __("Print Center"));
      }
    }
    frm.set_query("client", "clients", () => ({ filters: { disabled: 0 } }));
    frm.set_query("buffet", "buffets", () => ({ filters: { is_active: 1 } }));
    frm.set_query("location", "location_splits", () => ({ filters: { is_active: 1, is_service_location: 1 } }));
  }
});
