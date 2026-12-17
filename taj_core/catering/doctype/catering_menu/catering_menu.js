frappe.ui.form.on("Catering Menu", {
  refresh(frm) {
    frm.set_df_property(
      "dish_lines",
      "description",
      "Select the dishes served for each service period and meal."
    );

    if (frm.is_new()) return;

    frm.add_custom_button(
      __("Copy Menu"),
      () => {
        const currentYear =
          frm.doc.menu_year ||
          new Date().getFullYear();

        const dialog = new frappe.ui.Dialog({
          title: __("Copy Menu"),
          fields: [
            {
              fieldname: "catering_name",
              fieldtype: "Data",
              label: __("Menu Name"),
              reqd: 1,
              default: frm.doc.catering_name
            },
            {
              fieldname: "menu_year",
              fieldtype: "Int",
              label: __("Menu Year"),
              reqd: 1,
              default: currentYear + 1
            },
            {
              fieldname: "version_no",
              fieldtype: "Int",
              label: __("Version"),
              reqd: 1,
              default: 1
            }
          ],
          primary_action_label: __("Create Copy"),
          primary_action(values) {
            dialog.hide();

            return frm
              .call(
                "copy_for_new_version",
                values
              )
              .then((r) => {
                const name =
                  r.message &&
                  r.message.name;

                if (name) {
                  frappe.set_route(
                    "Form",
                    "Catering Menu",
                    name
                  );
                }
              });
          }
        });

        dialog.show();
      },
      __("Actions")
    );
  }
});
