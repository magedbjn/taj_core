frappe.ui.form.on("Catering Menu", {
  refresh(frm) {
    frm.set_df_property(
      "dish_lines",
      "description",
      "Select the dishes served for each service period and meal."
    );
  }
});
