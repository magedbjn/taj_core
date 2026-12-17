frappe.ui.form.on("Catering Production Plan", {
  refresh(frm) {
    if (!frm.is_new()) frm.add_custom_button(__("Generate Plan"), () => frm.call("generate_plan").then(() => frm.save()));
  },
  center(frm) {
    if (!frm.doc.center) return;
    frappe.db.get_value("Catering Center", frm.doc.center, "catering_menu").then(r => {
      if (r.message && r.message.catering_menu && !frm.doc.catering_menu) frm.set_value("catering_menu", r.message.catering_menu);
    });
  }
});
