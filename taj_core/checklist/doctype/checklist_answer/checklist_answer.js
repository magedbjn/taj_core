frappe.ui.form.on("Checklist Answer", {
    refresh(frm) {
        const grid = frm.get_field("answer").grid;

        grid.cannot_add_rows = true;
        grid.cannot_delete_rows = true;
        frm.refresh_field("answer");

        $(frm.fields_dict.answer.grid.wrapper).find(".grid-add-row").hide();
        $(frm.fields_dict.answer.grid.wrapper).find(".grid-remove-rows").hide();
        $(frm.fields_dict.answer.grid.wrapper).find(".btn-open-row, .grid-duplicate-row").hide();
    }
});

frappe.ui.form.on("Checklist Answer Question", {
    form_render(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        if (Number(row.qc_only)) return;
        apply_row_select_options(frm, cdt, cdn, row);
        sync_row_answer(frm, cdt, cdn);
    },

    yes_no_answer(frm, cdt, cdn) {
        sync_row_answer(frm, cdt, cdn);
    },

    int_answer(frm, cdt, cdn) {
        sync_row_answer(frm, cdt, cdn);
    },

    float_answer(frm, cdt, cdn) {
        sync_row_answer(frm, cdt, cdn);
    },

    select_answer(frm, cdt, cdn) {
        sync_row_answer(frm, cdt, cdn);
    }
});

function sync_row_answer(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    let value = "";

    if (row.type === "Yes/No") {
        value = row.yes_no_answer || "";
    } else if (row.type === "Int") {
        value = row.int_answer != null ? String(row.int_answer) : "";
    } else if (row.type === "Float") {
        value = row.float_answer != null ? String(row.float_answer) : "";
    } else if (row.type === "Select") {
        value = row.select_answer || "";
    }

    frappe.model.set_value(cdt, cdn, "answer", value);
}

function apply_row_select_options(frm, cdt, cdn, row) {
    if (row.type !== "Select") return;

    const grid_row = frm.fields_dict.answer.grid.grid_rows_by_docname[cdn];
    if (!grid_row || !grid_row.grid_form) return;

    const field = grid_row.grid_form.fields_dict.select_answer;
    if (!field) return;

    field.df.options = "\n" + (row.answer_select_options || "");
    field.refresh();
}

const checklistQualityMethods = "taj_core.checklist.doctype.checklist_qc_review.checklist_qc_review";

function canReviewChecklistQuality(frm) {
    return Number(frm.doc.qc_review_enabled) === 1
        && frm.doc.docstatus === 1
        && frm.doc.status === "Completed"
        && (frappe.session.user === "Administrator"
            || ["QC User", "Quality Manager"].some(role => frappe.user.has_role(role)));
}

async function showChecklistQualityReviews(frm) {
    const field = frm.get_field("qc_review_html");
    if (!field) return;

    const area = $(field.wrapper).empty();
    if (!canReviewChecklistQuality(frm)) {
        if (frm.doc.docstatus === 1 && Number(frm.doc.qc_review_enabled) === 1) {
            $("<p>", { class: "text-muted", text: __("Quality review is optional and recorded by Quality.") }).appendTo(area);
        }
        return;
    }

    const checklist = frm.doc.name;
    const reviews = await frappe.db.get_list("Checklist QC Review", {
        filters: { checklist_answer: checklist },
        fields: ["name", "result", "question_text", "owner", "creation", "notes", "evidence_photo", "non_conformance"],
        order_by: "creation desc",
        limit: 20,
    });
    if (frm.doc.name !== checklist) return;

    if (!reviews.length) {
        $("<p>", { class: "text-muted", text: __("No quality review has been recorded.") }).appendTo(area);
        return;
    }

    for (const review of reviews) {
        const card = $("<div>", { class: "border-bottom py-3" }).appendTo(area);
        $("<strong>").text([__(review.result), review.question_text || __("Overall checklist")].join(" · ")).appendTo(card);
        $("<div>", { class: "text-muted" }).text([review.owner, frappe.datetime.str_to_user(review.creation)].join(" · ")).appendTo(card);
        if (review.notes) $("<div>").text(review.notes).appendTo(card);
        if (/^\/(?:private\/)?files\//.test(review.evidence_photo || "")) {
            $("<a>", { href: review.evidence_photo, target: "_blank", rel: "noopener", text: __("Open photo") })
                .appendTo($("<div>").appendTo(card));
        }

        if (review.non_conformance) {
            $("<button>", { type: "button", class: "btn btn-link px-0" })
                .text(review.non_conformance)
                .on("click", () => frappe.set_route("Form", "Non Conformance", review.non_conformance))
                .appendTo(card);
        } else if (review.result === "Issue") {
            $("<button>", { type: "button", class: "btn btn-default btn-sm mt-2", text: __("Create Non Conformance") })
                .on("click", () => openChecklistNonConformanceDialog(frm, review.name))
                .appendTo(card);
        }
    }
}

function openChecklistQualityDialog(frm) {
    const byOption = new Map();
    const rows = (frm.doc.answer || []).map((row, index) => {
        const label = `${index + 1}. ${row.question}`;
        byOption.set(label, row.name);
        return label;
    });
    const overall = __("Overall checklist");
    const requestId = Array.from(
        crypto.getRandomValues(new Uint8Array(16)),
        value => value.toString(16).padStart(2, "0"),
    ).join("");
    const dialog = new frappe.ui.Dialog({
        title: __("Record Quality Review"),
        fields: [
            { fieldname: "question", fieldtype: "Select", label: __("Question"), options: [overall, ...rows].join("\n"), default: overall },
            { fieldname: "result", fieldtype: "Select", label: __("Review Result"), options: "\nPass\nIssue", reqd: 1 },
            { fieldname: "notes", fieldtype: "Small Text", label: __("Notes"), mandatory_depends_on: "eval:doc.result === 'Issue'" },
            { fieldname: "evidence_photo", fieldtype: "Attach Image", label: __("Evidence Photo") },
        ],
        primary_action_label: __("Record Review"),
        primary_action: async values => {
            dialog.get_primary_btn().prop("disabled", true);
            try {
                await frappe.call({
                    method: `${checklistQualityMethods}.record_review`,
                    args: {
                        checklist_answer: frm.doc.name,
                        result: values.result,
                        request_id: requestId,
                        answer_row: byOption.get(values.question),
                        notes: values.notes,
                        evidence_photo: values.evidence_photo,
                    },
                    type: "POST",
                });
                dialog.hide();
                await showChecklistQualityReviews(frm);
            } finally {
                dialog.get_primary_btn().prop("disabled", false);
            }
        },
    });
    dialog.show();
}

function openChecklistNonConformanceDialog(frm, reviewName) {
    const dialog = new frappe.ui.Dialog({
        title: __("Create Non Conformance"),
        fields: [
            { fieldname: "procedure", fieldtype: "Link", options: "Quality Procedure", label: __("Quality Procedure"), reqd: 1 },
        ],
        primary_action_label: __("Create"),
        primary_action: async values => {
            dialog.get_primary_btn().prop("disabled", true);
            try {
                const response = await frappe.call({
                    method: `${checklistQualityMethods}.create_non_conformance`,
                    args: { review_name: reviewName, procedure: values.procedure },
                    type: "POST",
                });
                dialog.hide();
                await showChecklistQualityReviews(frm);
                frappe.set_route("Form", "Non Conformance", response.message);
            } finally {
                dialog.get_primary_btn().prop("disabled", false);
            }
        },
    });
    dialog.show();
}

frappe.ui.form.on("Checklist Answer", {
    refresh(frm) {
        if (canReviewChecklistQuality(frm)) {
            frm.add_custom_button(__("Record Quality Review"), () => openChecklistQualityDialog(frm));
        }
        showChecklistQualityReviews(frm);
    },
});
