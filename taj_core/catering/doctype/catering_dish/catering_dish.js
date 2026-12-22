function fmt_num(value, empty_value = "—") {
    if (value === null || value === undefined || value === "") return empty_value;
    const n = Number(value);
    if (!Number.isFinite(n)) return frappe.utils.escape_html(String(value));
    // Display only: keep calculation precision internally, but show max 2 decimals.
    const rounded = Math.round((n + Number.EPSILON) * 100) / 100;
    return String(rounded);
}

function fmt_qty(qty, uom, empty_value = "—") {
    if (qty === null || qty === undefined || qty === "") return empty_value;
    const n = fmt_num(qty, empty_value);
    const unit = frappe.utils.escape_html(uom || "");
    return `${n} ${unit}`.trim() || empty_value;
}

function fmt_package(row, prefix) {
    const display = row[`${prefix}_display`] || "";
    if (String(display).startsWith("INCOMPLETE")) {
        return frappe.utils.escape_html(display);
    }
    const uom = row[`${prefix}_uom`];
    const qty = row[`${prefix}_qty`];
    if (display === "-") return "—";
    if (!uom && (qty === null || qty === undefined || qty === "")) return "—";
    return fmt_qty(qty, uom);
}

function format_output_summary(data, frm) {
    const lines = [];
    if (data.output_uom || data.output_basis || data.output_qty !== undefined) {
        lines.push(`<b>Calculated Output:</b> ${fmt_qty(data.output_qty, data.output_uom || "")}`);
    }
    if (frm.doc.batch_output_qty_per_batch) {
        lines.push(`<b>Exact Output / Full Batch:</b> ${fmt_qty(frm.doc.batch_output_qty_per_batch, frm.doc.output_uom || frm.doc.batch_output_uom || "")}`);
    }
    if (frm.doc.batch_person_capacity) {
        lines.push(`<b>Approx. Persons / Full Batch:</b> ${fmt_num(frm.doc.batch_person_capacity)} Persons`);
    }
    if (frm.doc.output_person_capacity) {
        lines.push(`<b>Approx. Persons / Output:</b> ${fmt_num(frm.doc.output_person_capacity)} Persons / ${frappe.utils.escape_html(frm.doc.output_uom || "Output")}`);
    }
    if (frm.doc.output_approx_weight_qty) {
        lines.push(`<b>Approx. Cooked Weight / Output:</b> ${fmt_qty(frm.doc.output_approx_weight_qty, frm.doc.output_approx_weight_uom || "Kg")} / ${frappe.utils.escape_html(frm.doc.output_uom || "Output")}`);
    }
    if (data.output_basis) {
        lines.push(`<b>Output Basis:</b> ${frappe.utils.escape_html(data.output_basis)}`);
    }
    return lines.length ? lines.join("<br>") : "—";
}

function format_item_cell(row) {
    const name = frappe.utils.escape_html(row.item_name || row.item_code || row.dish || "");
    const code = row.item_code ? `<div class="text-muted small">${frappe.utils.escape_html(row.item_code)}</div>` : "";
    return `${name}${code}`;
}

function format_role_cell(row) {
    const role = row.material_role || (row.row_kind === "Direct Item" ? "Direct Item" : "");
    const basis = row.calculation_basis || "";
    if (!role && !basis) return "—";
    return `${frappe.utils.escape_html(role)}${basis ? `<div class="text-muted small">${frappe.utils.escape_html(basis)}</div>` : ""}`;
}

function format_rule(row, prefix) {
    const required = row[`${prefix}_required`];
    const rule = row[`${prefix}_rule`];
    if (required === 0 || required === false) return "No";
    if (rule) return frappe.utils.escape_html(rule);
    return required ? "Yes" : "—";
}

function format_package_with_rule(row, prefix) {
    const required = row[`${prefix}_required`];
    if (required === 0 || required === false) return "No";
    const qty = fmt_package(row, prefix);
    const rule = row[`${prefix}_rule`] || "";
    if (!rule) return qty;
    return `${qty}<div class="text-muted small">${frappe.utils.escape_html(rule)}</div>`;
}

function recipe_method(frm) {
    if (frm.doc.recipe_method) return frm.doc.recipe_method;
    return frm.doc.batch_policy === "Partial Batch Allowed" ? "Total Recipe Load" : "Full Batch";
}

function apply_batch_ui(frm) {
    const is_batch = frm.doc.production_mode === "Batch Cook";
    const method = is_batch ? recipe_method(frm) : "";

    if (is_batch && !frm.doc.recipe_method) {
        frm.doc.recipe_method = method;
    }

    // One visible recipe choice replaces the old Batch Policy + calculation switches.
    frm.toggle_display("recipe_method", is_batch);
    frm.toggle_display("workstation_load_uom", is_batch && method === "Total Recipe Load");
    frm.toggle_display("workstation_load_qty", is_batch ? method !== "Full Batch" : ["Heat / Reheat", "Cook / Steam"].includes(frm.doc.production_mode));
    frm.toggle_display("output_container_capacity_qty", is_batch ? method === "Total Recipe Load" : ["Preparation Only", "Cook / Steam"].includes(frm.doc.production_mode));
    frm.toggle_display("batch_output_qty_per_batch", is_batch && method === "Full Batch" && !!frm.doc.output_uom);

    if (method === "Main Material Output") {
        frm.set_df_property("workstation_load_qty", "label", "Output Units / Run");
        frm.set_df_property("output_container_capacity_qty", "label", "Base Qty / Output UOM");
    } else if (method === "Total Recipe Load") {
        frm.set_df_property("workstation_load_qty", "label", "Recipe Load / Run");
        frm.set_df_property("output_container_capacity_qty", "label", "Recipe Load / Output UOM");
    } else {
        frm.set_df_property("workstation_load_qty", "label", "Capacity / Run");
        frm.set_df_property("output_container_capacity_qty", "label", "Base Qty / Output UOM");
    }

    const grid = frm.fields_dict.materials && frm.fields_dict.materials.grid;
    if (grid) {
        const full = method === "Full Batch";
        const main_output = method === "Main Material Output";
        ["full_batch_qty", "full_batch_uom", "full_batch_content_qty"].forEach(field => {
            grid.update_docfield_property(field, "hidden", full ? 0 : 1);
        });
        grid.update_docfield_property("qty_per_output", "hidden", main_output ? 0 : 1);
        grid.update_docfield_property("for_qty", "hidden", 0);
        grid.refresh();
    }
}

function sync_simple_uoms(frm) {
    const uom = frm.doc.serving_uom;
    if (!uom || frm.doc.production_mode === "Batch Cook") return;

    if (frm.doc.purchase_required) {
        frm.set_value("purchase_pack_content_uom", uom);
    }
    if (frm.doc.issue_required) {
        if (!frm.doc.issue_uom) frm.set_value("issue_uom", uom);
        frm.set_value("issue_conversion_uom", uom);
    }
    if (frm.doc.production_mode === "Heat / Reheat") {
        frm.set_value("handling_content_uom", uom);
        frm.set_value("input_qtyuom_same_as_output", 1);
        if (frm.doc.handling_uom) {
            frm.set_value("workstation_load_uom", frm.doc.handling_uom);
            frm.set_value("output_uom", frm.doc.handling_uom);
        }
    }
    if (["Preparation Only", "Cook / Steam"].includes(frm.doc.production_mode)) {
        frm.set_value("output_container_capacity_uom", uom);
    }
    if (frm.doc.production_mode === "Cook / Steam" && frm.doc.output_uom) {
        frm.set_value("workstation_load_uom", frm.doc.output_uom);
    }
}

function sync_material_row(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    if (!row || frm.doc.production_mode !== "Batch Cook") return;

    const method = recipe_method(frm);
    row.material_role = row.material_role || "Dependent";

    if (method === "Full Batch") {
        if (row.material_role === "Main Driver") {
            frappe.model.set_value(cdt, cdn, "calculation_basis", "Per Person");
            frappe.model.set_value(cdt, cdn, "for_qty", row.for_qty || 1);
            frappe.model.set_value(cdt, cdn, "for_uom", "Person");
            if (row.uom && !row.full_batch_uom) frappe.model.set_value(cdt, cdn, "full_batch_uom", row.uom);
            if (row.full_batch_uom && row.uom && row.full_batch_uom !== row.uom && row.full_batch_content_qty) {
                frappe.model.set_value(cdt, cdn, "full_batch_content_uom", row.uom);
            }
        } else {
            frappe.model.set_value(cdt, cdn, "calculation_basis", "Per Full Batch");
            frappe.model.set_value(cdt, cdn, "for_qty", 1);
            frappe.model.set_value(cdt, cdn, "for_uom", "");
        }
    } else {
        // Main Material Output and Total Recipe Load both keep truthful per-person demand.
        frappe.model.set_value(cdt, cdn, "calculation_basis", "Per Person");
        frappe.model.set_value(cdt, cdn, "for_qty", row.for_qty || 1);
        frappe.model.set_value(cdt, cdn, "for_uom", "Person");
    }

    const operational = method === "Total Recipe Load";
    if (!row.purchase_rounding) frappe.model.set_value(cdt, cdn, "purchase_rounding", operational ? "Nearest Whole" : "Exact");
    if (!row.issue_rounding) frappe.model.set_value(cdt, cdn, "issue_rounding", operational ? "Nearest Whole" : "Exact");

    if (row.uom && row.include_in_purchase) {
        frappe.model.set_value(cdt, cdn, "purchase_pack_content_uom", row.uom);
    }
    if (row.uom && row.include_in_warehouse_issue) {
        if (!row.issue_uom) frappe.model.set_value(cdt, cdn, "issue_uom", row.uom);
        frappe.model.set_value(cdt, cdn, "issue_conversion_uom", row.uom);
    }
}


frappe.ui.form.on("Catering Dish", {
    setup(frm) {
        frm.set_query("issue_uom", () => ({
            query: "erpnext.controllers.queries.get_item_uom_query",
            filters: { item_code: frm.doc.item_code || "" }
        }));
        frm.set_query("issue_uom", "materials", (doc, cdt, cdn) => ({
            query: "erpnext.controllers.queries.get_item_uom_query",
            filters: { item_code: locals[cdt][cdn].material_item || "" }
        }));
    },
    async item_code(frm) {
        const code = frm.doc.item_code;
        await frm.set_value({purchase_uom: "", issue_uom: ""});
        if (!code) return;
        const {message: item} = await frappe.db.get_value("Item", code, ["purchase_uom", "stock_uom"]);
        if (frm.doc.item_code !== code || !item) return;
        await frm.set_value({purchase_uom: item.purchase_uom || item.stock_uom, issue_uom: item.stock_uom});
    },
    refresh(frm) {
        apply_batch_ui(frm);
        if (!frm.is_new()) {
            frm.add_custom_button(__("Preview Calculation"), async () => {
                const r = await frm.call("preview_calculation", { person_qty: frm.doc.test_person_qty || 100 });
                const data = r.message || {};
                const first_workstation = (data.rows || []).find(x => x.workstation)?.workstation || frm.doc.default_workstation || "—";
                const first_temp = (data.rows || []).find(x => x.temperature_c)?.temperature_c || frm.doc.default_temperature || 0;
                const first_time = (data.rows || []).find(x => x.cooking_time_minutes)?.cooking_time_minutes || frm.doc.default_duration_minutes || 0;

                const rows = (data.rows || []).map(x => `
                    <tr>
                    <td>${format_item_cell(x)}</td>
                    <td>${format_role_cell(x)}</td>
                    <td>${fmt_qty(x.base_demand_qty, x.demand_uom)}</td>
                    <td>${fmt_qty(x.increase_qty, x.demand_uom)}</td>
                    <td>${fmt_qty(x.effective_demand_qty, x.demand_uom)}</td>
                    <td>${x.batch_display && x.batch_display !== "—" ? frappe.utils.escape_html(x.batch_display) : (x.batch_uom ? fmt_qty(x.batch_size, x.batch_uom) : "—")}</td>
                    <td>${fmt_qty(x.production_qty, x.production_uom)}</td>
                    <td>${format_package_with_rule(x, "purchase")}</td>
                    <td>${format_package_with_rule(x, "issue")}</td>
                    <td>${x.hide_runs ? "—" : fmt_num(x.runs)}</td>
                    </tr>`).join("");

                const warnings = (data.warnings || []).map(w =>
                    `<div class="alert alert-warning" style="margin:6px 0">${frappe.utils.escape_html(w)}</div>`
                ).join("");

                const process = frappe.utils.escape_html(data.production_mode || frm.doc.production_mode || "—");
                const workstation = frappe.utils.escape_html(first_workstation || "—");
                const recipe = frm.doc.production_mode === "Batch Cook" ? frappe.utils.escape_html(recipe_method(frm) || "—") : "—";
                const runs = fmt_num(data.runs);
                const summary = `
                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;margin:10px 0">
                        <div><b>Kitchen Process:</b><br>${process}</div>
                        <div><b>Workstation:</b><br>${workstation}</div>
                        <div><b>Recipe Method:</b><br>${recipe}</div>
                        <div><b>Runs:</b><br>${runs}</div>
                                                ${data.run_basis ? `<div><b>Run Basis:</b><br>${frappe.utils.escape_html(data.run_basis)}</div>` : ""}
                        ${data.recipe_total_load !== undefined ? `<div><b>Recipe Total Load:</b><br>${fmt_num(data.recipe_total_load)}</div>` : ""}
                        ${data.recipe_load_per_run ? `<div><b>Recipe Load / Run:</b><br>${fmt_num(data.recipe_load_per_run)}</div>` : ""}
                        ${data.recipe_load_per_output ? `<div><b>Recipe Load / Output:</b><br>${fmt_num(data.recipe_load_per_output)}</div>` : ""}
                        <div><b>Temperature:</b><br>${first_temp ? `${fmt_num(first_temp)} °C` : "—"}</div>
                        <div><b>Time / Run or Batch:</b><br>${first_time ? `${fmt_num(first_time)} min` : "—"}</div>
                    </div>`;

                frappe.msgprint({
                    title: __("Calculation Preview"),
                    wide: true,
                    message: `<div><b>Dish:</b> ${frappe.utils.escape_html(data.dish_name || data.dish || "")}</div>
                    <div><b>Persons:</b> ${fmt_num(data.person_qty || 0)}</div>
                    ${summary}${warnings}
                    <div style="overflow-x:auto;margin-top:10px">
                    <table class="table table-bordered table-sm" style="min-width:1250px;margin-bottom:10px"><thead><tr>
                    <th>Item</th><th>Role / Basis</th><th>Base Demand</th><th>Increase</th><th>Effective Demand</th><th>Batch Size</th><th>Production</th><th>Purchase</th><th>Issue / Receiving</th><th>Runs</th>
                    </tr></thead><tbody>${rows}</tbody></table></div>
                    <div class="well well-sm" style="margin-top:8px"><b>Output</b><br>${format_output_summary(data, frm)}</div>`
                });
            });
        }
    },
    production_mode(frm) {
        const process = frm.doc.production_mode || "No Kitchen";
        if (process === "No Kitchen" || process === "Preparation Only") frm.set_value("default_workstation", "");
        if (process === "Heat / Reheat") frm.set_value("input_qtyuom_same_as_output", 1);
        if (process === "Batch Cook") {
            frm.set_value("item_code", "");
            if (!frm.doc.recipe_method) frm.set_value("recipe_method", "Full Batch");
        }
        sync_simple_uoms(frm);
        apply_batch_ui(frm);
    },
    recipe_method(frm) {
        const method = recipe_method(frm);
        frm.set_value("batch_policy", method === "Full Batch" ? "Full Batch Only" : "Partial Batch Allowed");
        if (method === "Full Batch") {
            frm.set_value("workstation_load_qty", 0);
            frm.set_value("workstation_load_uom", "");
        } else if (method === "Main Material Output" && frm.doc.output_uom) {
            frm.set_value("workstation_load_uom", frm.doc.output_uom);
        }
        (frm.doc.materials || []).forEach(row => sync_material_row(frm, row.doctype, row.name));
        apply_batch_ui(frm);
    },
    serving_uom(frm) { sync_simple_uoms(frm); },
    purchase_required(frm) { sync_simple_uoms(frm); },
    issue_required(frm) { sync_simple_uoms(frm); },
    handling_uom(frm) { sync_simple_uoms(frm); },
    output_uom(frm) {
        sync_simple_uoms(frm);
        if (frm.doc.production_mode === "Batch Cook" && recipe_method(frm) === "Main Material Output" && frm.doc.output_uom) {
            frm.set_value("workstation_load_uom", frm.doc.output_uom);
        }
        apply_batch_ui(frm);
    }
});

frappe.ui.form.on("Catering Dish Material", {
    materials_add(frm, cdt, cdn) {
        if (frm.doc.production_mode !== "Batch Cook") return;
        const existing_driver = (frm.doc.materials || []).some(r => r.name !== cdn && r.material_role === "Main Driver");
        frappe.model.set_value(cdt, cdn, "material_role", existing_driver ? "Dependent" : "Main Driver");
        frappe.model.set_value(cdt, cdn, "include_in_purchase", 1);
        frappe.model.set_value(cdt, cdn, "include_in_warehouse_issue", 1);
        if (recipe_method(frm) === "Total Recipe Load") {
            frappe.model.set_value(cdt, cdn, "purchase_rounding", "Nearest Whole");
            frappe.model.set_value(cdt, cdn, "issue_rounding", "Nearest Whole");
        }
        sync_material_row(frm, cdt, cdn);
    },
    async material_item(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const code = row.material_item;
        await frappe.model.set_value(cdt, cdn, "purchase_uom", "");
        await frappe.model.set_value(cdt, cdn, "issue_uom", "");
        if (!code) return;
        const result = await frappe.db.get_value("Item", code, ["purchase_uom", "stock_uom"]);
        if (locals[cdt]?.[cdn]?.material_item !== code) return;
        const item = result.message || {};
        await frappe.model.set_value(cdt, cdn, "purchase_uom", item.purchase_uom || item.stock_uom || "");
        await frappe.model.set_value(cdt, cdn, "issue_uom", item.stock_uom || "");
        sync_material_row(frm, cdt, cdn);
    },
    material_role(frm, cdt, cdn) { sync_material_row(frm, cdt, cdn); },
    uom(frm, cdt, cdn) { sync_material_row(frm, cdt, cdn); },
    include_in_purchase(frm, cdt, cdn) { sync_material_row(frm, cdt, cdn); },
    include_in_warehouse_issue(frm, cdt, cdn) { sync_material_row(frm, cdt, cdn); },
    full_batch_uom(frm, cdt, cdn) { sync_material_row(frm, cdt, cdn); },
    full_batch_content_qty(frm, cdt, cdn) { sync_material_row(frm, cdt, cdn); }
});
