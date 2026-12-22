frappe.ui.form.on("Catering Production Plan", {
  refresh(frm) {
    if (frm.is_new()) return;

    if (frm.doc.docstatus === 0 && frm.perm[0]?.write) {
      frm.add_custom_button(__("Generate Plan"), () => {
        if (frm.is_dirty()) {
          frappe.msgprint(
            __("Save your changes before generating the Production Plan.")
          );
          return;
        }

        return frm.call("generate_plan").then(() => frm.save());
      });
    }

    if (frm.doc.material_request) {
      frm.add_custom_button(
        __("Open Material Request"),
        () => {
          frappe.set_route(
            "Form",
            "Material Request",
            frm.doc.material_request
          );
        },
        __("Purchase")
      );
    } else if (
      frm.doc.docstatus !== 2 && frm.perm[0]?.write &&
      ["Calculated", "Reviewed"].includes(
        frm.doc.calculation_status
      )
    ) {
      frm.add_custom_button(
        __("Create Material Request"),
        () => {
          if (frm.is_dirty()) {
            frappe.msgprint(
              __("Save the Production Plan before creating a Material Request.")
            );
            return;
          }

          return frm.call(
            "create_material_request"
          ).then((r) => {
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
          });
        },
        __("Purchase")
      );
    }
  },

  center(frm) {
    if (!frm.doc.center) return;
    const selectedCenter = frm.doc.center;

    frappe.db
      .get_value(
        "Catering Center",
        frm.doc.center,
        "catering_menu"
      )
      .then((r) => {
        if (
          frm.doc.center === selectedCenter &&
          r.message &&
          r.message.catering_menu &&
          !frm.doc.catering_menu
        ) {
          frm.set_value(
            "catering_menu",
            r.message.catering_menu
          );
        }
      });
  }
});
