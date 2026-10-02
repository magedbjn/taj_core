frappe.ui.form.on("Catering Production Plan", {
  refresh(frm) {
    if (!frm.is_new()) {
      frm.add_custom_button(__("Generate Plan"), async () => {
        await frm.call("generate_plan");
        await frm.save();
        frm.refresh();
      });
    }
  }
});
