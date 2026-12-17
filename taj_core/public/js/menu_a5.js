
(() => {
    const method =
        "taj_core.taj_manufacturing.printing.menu_a5.get_print_options";

    function fitMenuLayout(inner) {
        const instructions = inner.querySelector(".instructions-block");
        const note = inner.querySelector(".production-note");

        if (!instructions || !note) {
            throw new Error("Incomplete Menu A5 layout");
        }

        const cells = [...inner.querySelectorAll(".item-row td")];
        const names = [...inner.querySelectorAll(".shrink-cell")];
        const view = inner.ownerDocument.defaultView;

        const originalFonts = names.map(el =>
            parseFloat(view.getComputedStyle(el).fontSize)
        );

        const layouts = [
            {name: "normal", font: 8, padding: 0.30},
            {name: "compact", font: 8, padding: 0.15},
            {name: "compact-plus", font: 7.5, padding: 0.05},
            {name: "compact-extra", font: 7.25, padding: 0.05},
            {name: "dense", font: 7, padding: 0.05}
        ];

        for (const layout of layouts) {
            if (layout.name !== "normal") {
                cells.forEach(el => {
                    el.style.setProperty(
                        "padding-top",
                        layout.padding + "mm",
                        "important"
                    );

                    el.style.setProperty(
                        "padding-bottom",
                        layout.padding + "mm",
                        "important"
                    );

                    el.style.setProperty(
                        "font-size",
                        layout.font + "pt",
                        "important"
                    );
                });

                names.forEach((el, index) => {
                    el.style.setProperty(
                        "font-size",
                        Math.min(
                            originalFonts[index],
                            layout.font * 96 / 72
                        ) + "px",
                        "important"
                    );
                });
            }

            const overflow =
                instructions.getBoundingClientRect().bottom -
                note.getBoundingClientRect().top;

            const truncated = names.some(el =>
                el.scrollWidth > el.clientWidth + 1
            );

            if (overflow <= -(0.5 * 96 / 25.4) && !truncated) {
                inner.dataset.menuA5Layout = layout.name;
                return true;
            }
        }

        inner.dataset.menuA5Layout = "overflow";
        return false;
    }

    async function start(frm, manufacture) {
        if (frm.is_dirty()) {
            frappe.msgprint(__("Save the document before printing."));
            return;
        }

        const {message: result} = await frappe.call({
            method,
            args: {
                doctype: frm.doctype,
                name: frm.doc.name,
                manufacture
            },
            freeze: true
        });

        if (result.needs_manufacture) {
            if (result.options.length === 1) {
                return start(frm, result.options[0].name);
            }

            const select = new frappe.ui.Dialog({
                title: __("Select Manufacture Entry"),
                fields: [{
                    fieldtype: "Select",
                    fieldname: "manufacture",
                    label: __("Manufacture Entry"),
                    options: result.options.map(r => ({
                        label: r.name + " (" + r.qty + ")",
                        value: r.name
                    })),
                    reqd: 1
                }],
                primary_action_label: __("Continue"),
                primary_action(values) {
                    select.hide();
                    start(frm, values.manufacture);
                }
            });

            select.show();
            return;
        }

        const fields = [{
            fieldtype: "Date",
            fieldname: "expiry",
            label: __("Expiry Date"),
            reqd: 0,
            default: result.expiry || ""
        }];

        const dialog = new frappe.ui.Dialog({
            title: __("Print Menu A5"),
            fields,
            primary_action_label: __("Print"),

            primary_action(values) {
                if (values.expiry && result.expiry && values.expiry > result.expiry) {
                    frappe.msgprint(
                        __("Expiry cannot exceed the earliest known allocated batch expiry.")
                    );
                    return;
                }

                const args = new URLSearchParams({
                    doctype: frm.doctype,
                    name: frm.doc.name,
                    format: "TAJ Menu A5 " + frm.doctype,
                    no_letterhead: "0",
                    taj_menu_expiry: values.expiry || ""
                });

                if (manufacture) {
                    args.set("taj_menu_manufacture", manufacture);
                }

                const win = window.open(
                    "/printview?" + args.toString(), "_blank"
                );

                if (!win) {
                    frappe.msgprint(__("Popup was blocked by the browser."));
                    return;
                }

                dialog.hide();

                let attempts = 0;

                const timer = setInterval(async () => {
                    if (win.closed || ++attempts > 150) {
                        clearInterval(timer);
                        return;
                    }

                    try {
                        const doc = win.document;

                        if (
                            doc.readyState !== "complete"
                            || win.location.href === "about:blank"
                        ) return;

                        clearInterval(timer);

                        const inner = doc.querySelector(".menu-inner");

                        if (!inner) return;

                        if (doc.fonts) await doc.fonts.ready;

                        await Promise.all(
                            Array.from(doc.images).map(image =>
                                image.decode
                                    ? image.decode().catch(() => {})
                                    : Promise.resolve()
                            )
                        );

                        if (!fitMenuLayout(inner)) {
                            win.close();

                            frappe.msgprint(
                                __("The menu does not fit on one A5 page. Review the layout before printing.")
                            );

                            return;
                        }

                        win.focus();
                        win.print();

                    } catch (error) {
                        clearInterval(timer);

                        frappe.msgprint(
                            __("Unable to check the A5 print layout automatically.")
                        );
                    }
                }, 200);
            }
        });

        dialog.show();


    }

    for (const doctype of ["BOM", "Work Order"]) {
        frappe.ui.form.on(doctype, {
            refresh(frm) {
                if (frm.is_new() || frm.doc.docstatus === 2) return;

                frm.add_custom_button(
                    __("Menu A5"),
                    () => start(frm),
                    __("Taj")
                );
            }
        });
    }
})();
