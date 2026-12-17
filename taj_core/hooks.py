app_name = "taj_core"
app_title = "Taj Core"
app_publisher = "Maged Bajandooh"
app_description = "Core Customizations and common utilities for Taj ERPNext implementation"
app_email = "m.bajandooh@tajff.sa"
app_license = "mit"

app_logo_url = "/assets/taj_core/images/taj-core-logo.png"
app_home = "/desk/taj"

add_to_apps_screen = [
    {
        "name": app_name,
        "title": app_title,
        "logo": app_logo_url,
        "route": app_home,
        "sequence_id": 10,
    }
]

required_apps = ["erpnext", "hrms"]

fixtures = [{"dt": "Role", "filters": [["name", "=", "Checklist Department Reassign"]]}]

app_include_js = [
    "/assets/taj_core/js/item_uom.js",
]


doctype_js = {
    "Material Request": "public/js/material_request.js",
    "Purchase Order": "public/js/purchase_order.js",
    "Item": "public/js/nutrition_facts_navigation.js",
    "BOM": ["public/js/bom.js", "public/js/nutrition_facts_navigation.js", "public/js/menu_a5.js"],
    "Production Plan": "public/js/production_plan.js",
    "Work Order": ["public/js/work_order.js", "public/js/menu_a5.js"],
    "Job Card": ["public/js/job_card.js", "public/js/nutrition_facts_navigation.js"],
    "Leave Encashment": "public/js/leave_encashment.js",
}

permission_query_conditions = {
    "Checklist Answer": "taj_core.checklist.permissions.checklist_answer_query_conditions",
    "Checklist Action": "taj_core.checklist.permissions.checklist_action_query_conditions",
    "Checklist QC Review": "taj_core.checklist.permissions.checklist_qc_review_query_conditions",
    "Employee Document Template":
        "taj_core.peopleops.doctype.employee_document_template.employee_document_template.get_permission_query_conditions",
    "Employee Letter Request":
        "taj_core.peopleops.doctype.employee_letter_request.employee_letter_request.get_permission_query_conditions",
}

has_permission = {
    "Checklist Answer": "taj_core.checklist.permissions.checklist_answer_has_permission",
    "Checklist Action": "taj_core.checklist.permissions.checklist_action_has_permission",
    "Checklist QC Review": "taj_core.checklist.permissions.checklist_qc_review_has_permission",
     "Employee Document Template":
        "taj_core.peopleops.doctype.employee_document_template.employee_document_template.has_permission",
    "Employee Letter Request":
        "taj_core.peopleops.doctype.employee_letter_request.employee_letter_request.has_permission",
}

scheduler_events = {
	"daily": [
		"taj_core.company_documents.doctype.license.license.scheduled_status_update",
        "taj_core.qc.doctype.supplier_qualification.supplier_qualification.update_certificate_statuses",
        "taj_core.checklist.scheduler.daily_checklist_scheduler",
        "taj_core.peopleops.doctype.employee_letter_request.employee_letter_request.update_expired_employee_letters",
	],
    "cron": {
        "0 */4 * * *": [
            "taj_core.checklist.scheduler.process_open_checklist_deadlines",
        ],
    },
}

override_doctype_class = {                
    "Production Plan": "taj_core.overrides.production_plan.CustomProductionPlan",
    "Purchase Invoice": "taj_core.overrides.purchase_invoice.TajPurchaseInvoice",
    "Party Specific Item": "taj_core.overrides.party_specific_item.TajPartySpecificItem",
    "Leave Application": "taj_core.overrides.leave_application.LeaveApplication",
    "Stock Entry": "taj_core.overrides.stock_entry.CustomStockEntry",
    "Leave Encashment": "taj_core.overrides.leave_encashment.TajLeaveEncashment",
    "Gratuity": "taj_core.overrides.gratuity.CustomGratuity",
}

override_whitelisted_methods = {
    "hrms.hr.doctype.leave_application.leave_application.get_number_of_leave_days":
        "taj_core.overrides.leave_application.get_number_of_leave_days",
    "erpnext.manufacturing.doctype.work_order.work_order.create_pick_list":
		"taj_core.overrides.work_order.create_pick_list",
}

doc_events = {
    "Employee": {
        "on_update": "taj_core.peopleops.doctype.employee_letter_signatory.employee_letter_signatory.sync_signatory_with_employee_status",
    },
    "Work Order": {
        "on_update_after_submit": "taj_core.checklist.production.on_work_order_update_after_submit",
    },
    "Stock Entry": {
        "on_submit": "taj_core.checklist.production.on_stock_entry_submit",
    },
    "BOM": {
        "validate": "taj_core.rnd.doctype.product_proposal_trial.product_proposal_trial.validate_bom_trial_source",
    },
    "Sensory Feedback": {
        "after_insert": "taj_core.rnd.doctype.sensory_feedback.sensory_feedback.sync_to_product_proposal"
    },
    "Payment Entry": {
        "on_submit": "taj_core.custom.expenses_claim.update_expense_claim_status_on_payment",
        "on_cancel": "taj_core.custom.expenses_claim.revert_expense_claim_status_on_cancel"
    },
    "Journal Entry": {
        "on_submit": "taj_core.custom.expenses_claim.update_expense_claim_status_on_payment",
        "on_cancel": "taj_core.custom.expenses_claim.revert_expense_claim_status_on_cancel",
    },
    "Supplier": {
        "before_insert": "taj_core.integrations.supplier_hooks.ensure_supplier_group_required",
        "validate": "taj_core.integrations.supplier_hooks.validate_supplier_group",
        "after_insert": "taj_core.integrations.supplier_hooks.create_qualification_for_new_supplier",
    },

    "Supplier Qualification Settings": {
        "on_update": "taj_core.integrations.supplier_hooks._clear_qualified_groups_cache",
        "after_insert": "taj_core.integrations.supplier_hooks._clear_qualified_groups_cache",
        "on_trash": "taj_core.integrations.supplier_hooks._clear_qualified_groups_cache",
    },

    "Supplier Qualification": {
        "before_save": [
            "taj_core.qc.doctype.supplier_qualification.supplier_qualification.before_save_capture_status",
            "taj_core.qc.doctype.supplier_qualification.supplier_qualification.dedupe_approved_items"
        ],
        "validate": [
            "taj_core.qc.doctype.supplier_qualification.supplier_qualification.validate_approval_status"
        ],
    },

    "Purchase Order": {
        "before_save": [
            "taj_core.qc.doctype.supplier_qualification.supplier_qualification.auto_set_item_status_for_po"
        ],
        "before_submit": [
            "taj_core.qc.doctype.supplier_qualification.supplier_qualification.validate_items_against_qualification",
        ]
    },

    "Purchase Receipt": {
        "before_submit": [
            "taj_core.qc.doctype.supplier_qualification.supplier_qualification.validate_items_against_qualification",
        ]
    },

    "Purchase Invoice": {
        "before_submit": [
            "taj_core.qc.doctype.supplier_qualification.supplier_qualification.validate_items_against_qualification",
        ]
    },

    "Request for Quotation": {
        "before_submit": "taj_core.qc.doctype.supplier_qualification.supplier_qualification.validate_items_against_qualification",
    },

    "Supplier Quotation": {
        "before_submit": "taj_core.qc.doctype.supplier_qualification.supplier_qualification.validate_items_against_qualification",
    },
    "Item":{
        'before_insert': "taj_core.custom.item.update_item_batch_no",
        'before_save': "taj_core.qc.doctype.raw_material_specification.override.item.raw_material_specification"
    },
    "Leave Application": {
        "before_save": "taj_core.overrides.leave_application.before_save_set_total_leave_days",
    },
    # ============================================================
    # Job Card Board Realtime hooks
    # - Publish realtime updates on Job Card changes
    # ============================================================
    "Job Card": {
        "on_update": "taj_core.taj_core.page.job_card_board.job_card_board.job_card_changed",
        "on_trash": "taj_core.taj_core.page.job_card_board.job_card_board.job_card_changed",
        "validate": "taj_core.taj_core.page.job_card_board.job_card_board.job_card_validate_metal_detector_guard"
    },
}



# Taj brand-specific BOM requirements: additive hooks (v16).
from taj_core.brand.registration import register_hooks as _taj_register_brand_hooks
_taj_register_brand_hooks(doc_events, override_whitelisted_methods)

# v16 additive Pick List behavior: native controller + Taj Brand mixin.
extend_doctype_class = {
    "Pick List": ["taj_core.brand.pick_list.BrandAwarePickList"],
}


before_migrate = "taj_core.checklist.schedule_migration.before_migrate"
after_migrate = [
    "taj_core.checklist.schedule_migration.after_migrate",
    "taj_core.brand.setup.apply",
]
after_install = [
    "taj_core.install.after_install",
    "taj_core.brand.setup.apply",
]
before_uninstall = "taj_core.uninstall.before_uninstall"

# BEGIN TAJ QC QUALITY MEETING ATTENDEES V16
# Native app-level script, scoped to Quality Meeting (not a Client Script record).
doctype_js["Quality Meeting"] = "public/js/quality_meeting.js"
# Enforce uniqueness and refresh names on the server, including API saves.
doc_events.setdefault("Quality Meeting", {})["validate"] = (
    "taj_core.qc.quality_meeting.validate_attendees"
)
# END TAJ QC QUALITY MEETING ATTENDEES V16

# BEGIN TAJ_NUTRITION_AUTO_V2
jinja = {
    "methods": [
        "taj_core.qc.nutrition_label_service.get_public_print_context",
        "frappe.utils.print_format_generator.get_qr_code",
        "taj_core.checklist.print_context.get_checklist_audit_reviews",
        "taj_core.taj_manufacturing.printing.menu_a5.get_menu_a5_context",
    ]
}
# END TAJ_NUTRITION_AUTO_V2



# BEGIN TAJ_PICK_LIST_RECEIVING_V03
# Additive Pick List QR button; preserves all pre-existing hooks.
_taj_receiving_js = "public/js/pick_list_receiving_qr.js"
_taj_receiving_existing = doctype_js.get("Pick List")
if isinstance(_taj_receiving_existing, list):
    if _taj_receiving_js not in _taj_receiving_existing:
        _taj_receiving_existing.append(_taj_receiving_js)
elif isinstance(_taj_receiving_existing, str):
    if _taj_receiving_existing != _taj_receiving_js:
        doctype_js["Pick List"] = [_taj_receiving_existing, _taj_receiving_js]
else:
    doctype_js["Pick List"] = _taj_receiving_js
# END TAJ_PICK_LIST_RECEIVING_V03


# TAJ PURCHASE BRAND V16 LOCAL FIX
# Additive only: preserve all existing hooks, including local Pick List work.
for _taj_purchase_dt in ("Purchase Order", "Purchase Receipt", "Purchase Invoice", "Supplier Quotation"):
    _taj_purchase_mixin = "taj_core.brand.purchase_brand_v16.PurchaseBrandMixin"
    _taj_mixins = extend_doctype_class.setdefault(_taj_purchase_dt, [])
    if _taj_purchase_mixin not in _taj_mixins:
        _taj_mixins.append(_taj_purchase_mixin)
    _taj_purchase_js = "public/js/purchase_brand_v16.js"
    _taj_scripts = doctype_js.get(_taj_purchase_dt, [])
    if isinstance(_taj_scripts, str):
        _taj_scripts = [_taj_scripts]
    if _taj_purchase_js not in _taj_scripts:
        _taj_scripts = [*_taj_scripts, _taj_purchase_js]
    doctype_js[_taj_purchase_dt] = _taj_scripts
