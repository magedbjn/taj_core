frappe.listview_settings["Catering Production Plan"] = {
  onload(listview) {
    listview.page.add_actions_menu_item(
      __("Create Consolidated Material Request"),
      () => {
        const selected =
          listview.get_checked_items() || [];

        const names = selected.map(
          (row) => row.name
        );

        if (names.length < 2) {
          frappe.msgprint(
            __("Select at least two Production Plans.")
          );
          return;
        }

        frappe.call({
          method:
            "taj_core.catering.services.consolidated_purchase.create_consolidated_material_request",
          args: {
            plan_names: JSON.stringify(names)
          },
          freeze: true,
          freeze_message:
            __("Building consolidated purchase requirement..."),
          callback(r) {
            const name =
              r.message &&
              r.message.material_request;

            if (name) {
              frappe.set_route(
                "Form",
                "Material Request",
                name
              );
            }
          }
        });
      }
    );
  }
};
