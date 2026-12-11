from hub_erp import __version__


def _asset(path):
	return f"/assets/hub_erp/{path}?v={__version__}"


app_name = "hub_erp"
app_title = "Hub ERP"
app_publisher = "Hub Core"
app_description = (
	"The ERP side of the Hub: the ERP as the front door, the Person id, the Hub's API user, and site setup"
)
app_email = ""
app_license = "mit"

required_apps = ["erpnext", "payments", "webshop"]

jinja = {
	"methods": [
		"hub_erp.front_door.sign_in_link.short_sign_in_link",
		"hub_erp.service.contractors.offer_link.contractor_offer_links",
	]
}
website_redirects = [
	{
		"source": "/signin",
		"target": "/api/method/frappe.www.login.login_via_key",
		"redirect_http_status": 302,
		"forward_query_parameters": True,
	},
	{
		"source": "/guest-order",
		"target": "/api/method/hub_erp.shop.guest.order_link.open_order",
		"redirect_http_status": 302,
		"forward_query_parameters": True,
	},
	{
		"source": "/contractor-offer",
		"target": "/api/method/hub_erp.service.contractors.offer_pages.open_offer",
		"redirect_http_status": 302,
		"forward_query_parameters": True,
	},
]

hub_erp_state_fields = {
	"Address": {"state": "country"},
	"Lead": {"state": "country"},
	"Opportunity": {"state": "country"},
	"Tax Rule": {"billing_state": "billing_country", "shipping_state": "shipping_country"},
	"Warehouse": {"state": "System Settings"},
	"Contact Us Settings": {"state": "country"},
}

doc_events = {
	"User": {
		"before_validate": [
			"hub_erp.front_door.person_id.give_person_id",
			"hub_erp.usernames.apply.give_username",
		],
		"validate": "hub_erp.access.module_access.set_blocked_modules",
		"on_update": "hub_erp.ai_agents.agent_records.follow_user",
	},
	"Item": {
		"before_validate": "hub_erp.barcodes.item_barcode.add_item_code_barcode",
		"validate": [
			"hub_erp.item_suppliers.part_numbers.fill_supplier_part_numbers",
			"hub_erp.spec_attributes.expected.add_expected_rows",
			"hub_erp.spec_attributes.values.validate_spec_values",
			"hub_erp.retiring.warning.warn_of_open_orders",
			"hub_erp.service.terms.check_terms",
		],
		"on_update": "hub_erp.shop.catalog_rule.on_item_update",
	},
	"Address": {"on_update": "hub_erp.geolocation.geocoding.address.queue_geocode"},
	"Website Settings": {"validate": "hub_erp.branding.brand_fields.validate_theme"},
	"Geolocation Settings": {
		"validate": "hub_erp.geolocation.settings_check.validate",
		"on_update": "hub_erp.maps.tiles.clear_boot",
	},
	"Item Price": {
		"on_update": "hub_erp.shop.catalog_rule.on_price_change",
		"after_delete": "hub_erp.shop.catalog_rule.on_price_change",
	},
	"File": {
		"after_insert": "hub_erp.item_explorer.thumbnails.queue_thumbnail",
		"on_update": "hub_erp.item_explorer.thumbnails.rescope_thumbnail",
		"on_trash": "hub_erp.item_explorer.thumbnails.remove_private_thumbnail",
	},
	"Sales Order": {
		"validate": [
			"hub_erp.shipping.partner_send.check_held_lines",
			"hub_erp.shipping.fulfillment_points.set_points",
			"hub_erp.shipping.point_warehouses.fill_warehouses",
			"hub_erp.retiring.sales_order.refuse_retiring_parts_beyond_stock",
			"hub_erp.service.warranty_gate.check_order",
			"hub_erp.price_floor.check.check_floor",
			"hub_erp.tax_service.estimate.set_tax",
		],
		"before_submit": "hub_erp.tax_service.reporting.check_submit",
		"before_cancel": "hub_erp.shipping.partner_send.check_order_cancel",
		"before_update_after_submit": [
			"hub_erp.shipping.partner_send.check_held_lines",
			"hub_erp.shipping.fulfillment_points.set_points",
			"hub_erp.retiring.sales_order.refuse_added_retiring_parts_beyond_stock",
			"hub_erp.price_floor.check.check_changed_lines",
			"hub_erp.tax_service.estimate.update_tax",
		],
		"on_update": "hub_erp.service.billing.on_order_update",
		"on_cancel": ["hub_erp.service.billing.on_order_gone", "hub_erp.service.rma.events.forget"],
		"on_trash": ["hub_erp.service.billing.on_order_gone", "hub_erp.service.rma.events.forget"],
		"on_change": "hub_erp.shipping.orders.on_sales_order_change",
		"onload": [
			"hub_erp.shipping.partner_send.partner_notes_count",
			"hub_erp.shipping.manual_note.show_flow",
		],
	},
	"Sales Order Item": {
		"before_update_after_submit": [
			"hub_erp.service.warranty_gate.check_raised_free_line",
			"hub_erp.shipping.partner_send.check_held_line_change",
		],
		"on_trash": "hub_erp.shipping.partner_send.check_held_line_delete",
	},
	"Integration Request": {"onload": "hub_erp.integration_request.retry.show_retry"},
	"Quotation": {
		"validate": [
			"hub_erp.price_floor.check.check_floor",
			"hub_erp.tax_service.estimate.set_tax",
		],
	},
	"Stock Reservation Entry": {"on_change": "hub_erp.shipping.orders.on_reservation_change"},
	"Payment Request": {
		"validate": "hub_erp.tax_service.payment_gate.check_payment_request",
		"on_change": "hub_erp.shipping.orders.on_payment_change",
	},
	"Payment Entry": {"on_change": "hub_erp.shipping.orders.on_payment_change"},
	"Stock Settings": {"on_update": "hub_erp.shipping.settings.on_stock_settings_update"},
	"Supplier Group": {"validate": "hub_erp.purchasing.order_cycle.validate_supplier_group"},
	"Buying Settings": {"validate": "hub_erp.purchasing.settings.validate_buying_settings"},
	"Supplier Quotation": {
		"before_validate": "hub_erp.supplier_pi.quotation.before_validate",
		"validate": "hub_erp.supplier_pi.quotation.validate",
	},
	"Delivery Note": {
		"validate": [
			"hub_erp.shipping.payment_hold.check_paid",
			"hub_erp.service.billing.set_warranty_expense_account",
			"hub_erp.shipping.partner_send.check_partner_note",
		],
		"before_submit": "hub_erp.shipping.scan.check_scanned",
		"on_submit": [
			"hub_erp.service.rma.events.on_delivery_note_submit",
			"hub_erp.service.sales.on_delivery_note_submit",
			"hub_erp.service.billing.on_shipment_submit",
			"hub_erp.shipping.partner_send.make_backorder",
		],
		"before_discard": "hub_erp.shipping.partner_send.check_note_discard",
		"before_cancel": "hub_erp.service.sales.before_cancel",
		"on_cancel": [
			"hub_erp.service.sales.on_cancel",
			"hub_erp.service.rma.events.forget",
			"hub_erp.service.billing.on_shipment_gone",
		],
		"on_trash": ["hub_erp.shipping.partner_send.check_note_delete", "hub_erp.service.rma.events.forget"],
		"on_change": "hub_erp.shipping.orders.on_delivery_note_change",
		"after_delete": "hub_erp.shipping.orders.on_delivery_note_change",
	},
	"Sales Invoice": {
		"validate": [
			"hub_erp.shipping.payment_hold.check_paid",
			"hub_erp.service.rma.events.check_sales_invoice",
			"hub_erp.service.billing.set_warranty_expense_account",
			"hub_erp.tax_service.estimate.set_tax",
		],
		"before_submit": "hub_erp.tax_service.reporting.check_submit",
		"on_submit": [
			"hub_erp.tax_service.reporting.report_submit",
			"hub_erp.service.sales.on_sales_invoice_submit",
			"hub_erp.service.rma.events.on_sales_invoice_submit",
			"hub_erp.service.billing.on_shipment_submit",
		],
		"before_cancel": "hub_erp.service.sales.before_cancel",
		"on_cancel": [
			"hub_erp.tax_service.reporting.report_cancel",
			"hub_erp.service.sales.on_cancel",
			"hub_erp.service.rma.events.forget",
			"hub_erp.service.billing.on_shipment_gone",
		],
		"on_trash": "hub_erp.service.rma.events.forget",
		"on_change": "hub_erp.shipping.orders.on_sales_invoice_change",
	},
	"Stock Entry": {
		"on_submit": "hub_erp.service.rma.events.on_stock_entry_submit",
		"on_cancel": ["hub_erp.service.billing.on_entry_gone", "hub_erp.service.rma.events.forget"],
		"on_trash": ["hub_erp.service.billing.on_entry_gone", "hub_erp.service.rma.events.forget"],
	},
	"Purchase Receipt": {
		"on_cancel": ["hub_erp.service.rma.events.forget", "hub_erp.service.billing.on_sent_out_gone"],
		"on_trash": ["hub_erp.service.rma.events.forget", "hub_erp.service.billing.on_sent_out_gone"],
	},
	"Stock Ledger Entry": {
		"on_submit": [
			"hub_erp.service.stock.restamp_moved_serials",
			"hub_erp.shipping.auto_reserve.on_stock_added",
		]
	},
	"Issue": {
		"before_validate": "hub_erp.service.claims.fill_customer_from_unit",
		"validate": [
			"hub_erp.service.claims.check_conversation_url",
			"hub_erp.service.case_issue_types.check_case_issue_types",
		],
	},
	"Warranty Claim": {
		"validate": [
			"hub_erp.service.claims.check_parts",
			"hub_erp.service.warranty_gate.check_claim",
			"hub_erp.service.visits.check_part_visits",
			"hub_erp.service.visits.refuse_cancel_with_open_task",
		],
		"on_update": [
			"hub_erp.service.warranty_gate.comment_override",
			"hub_erp.service.rma.events.on_claim_update",
			"hub_erp.service.claims.resolve_issue_of",
		],
		"on_trash": "hub_erp.service.rma.events.forget",
		"after_insert": "hub_erp.service.review.workflows.start_accepted",
	},
	"Support Settings": {"on_update": "hub_erp.access.override_rights.on_support_settings_update"},
	"Maintenance Visit": {"on_submit": "hub_erp.service.claims.on_maintenance_visit_submit"},
	"Installation Note": {
		"on_submit": "hub_erp.service.installation.on_installation_note_submit",
		"on_cancel": "hub_erp.service.installation.on_installation_note_cancel",
	},
	"Assignment Rule": {"validate": "hub_erp.service.contractors.dispatcher_rule.refuse_enabling"},
	"Task": {
		"before_insert": "hub_erp.service.visits.claim_on_insert",
		"after_insert": "hub_erp.service.review.workflows.start_accepted",
		"validate": [
			"hub_erp.service.visits.require_completion_status",
			"hub_erp.service.contractors.visit_skills.add_model_skills",
			"hub_erp.service.contractors.review.drop_review_date",
		],
		"on_update": [
			"hub_erp.service.visits.on_task_update",
			"hub_erp.service.contractors.offers.on_task_update",
		],
	},
	"Purchase Invoice": {"validate": "hub_erp.service.contractors.purchase_invoice.check_purchase_invoice"},
	"Timesheet": {"before_validate": "hub_erp.service.visits.default_billable"},
	"*": {
		"before_validate": [
			"hub_erp.workflow_guards.edit_guard.refuse_edit_outside_allow_edit",
			"hub_erp.phone.hook.clean_phone_numbers",
		],
		"before_submit": "hub_erp.workflow_guards.submit_guard.refuse_skipped_submit",
		"on_update": [
			"hub_erp.hub_erp.doctype.exploded_view.exploded_view.show_drawing",
			"hub_erp.service.offer_rules.runner.on_update",
		],
	},
}
for _doctype in hub_erp_state_fields:
	doc_events.setdefault(_doctype, {})["validate"] = "hub_erp.state_list.validate.check_states"

auto_cancel_exempted_doctypes = ["Warranty Coverage"]

doctype_js = {
	"BOM": "public/js/bom.js",
	"Issue": [
		"public/js/service_coverage.js",
		"public/js/form_section.js",
		"public/js/coverage_pill.js",
		"public/js/register_serial.js",
		"public/js/serial_picker.js",
		"public/js/case_path.js",
		"public/js/solve_remotely.js",
		"public/js/issue.js",
		"public/js/rma_buttons.js",
	],
	"Customer": [
		"public/js/service_coverage.js",
		"public/js/form_section.js",
		"public/js/register_serial.js",
		"public/js/customer.js",
	],
	"Delivery Note": [
		"public/js/form_section.js",
		"public/js/case_path.js",
		"public/js/delivery_note.js",
		"public/js/part_scan.js",
		"public/js/pack_finish.js",
		"public/js/delivery_note_scan.js",
		"public/js/delivery_note_short.js",
		"public/js/delivery_note_partner.js",
		"public/js/rma_buttons.js",
		"public/js/delivery_note_tracking.js",
	],
	"Pick List": ["public/js/part_scan.js", "public/js/pack_finish.js", "public/js/pick_list_scan.js"],
	"Sales Order": [
		"public/js/form_section.js",
		"public/js/case_path.js",
		"public/js/sales_order.js",
		"public/js/sales_order_partner.js",
		"public/js/price_floor.js",
	],
	"Integration Request": "public/js/integration_request.js",
	"Quotation": "public/js/price_floor.js",
	"Sales Invoice": "public/js/rma_buttons.js",
	"Serial No": ["public/js/rma_buttons.js", "public/js/serial_warranty.js"],
	"Item": "public/js/item.js",
	"Warranty Coverage": "public/js/service_coverage.js",
	"Warranty Claim": [
		"public/js/service_coverage.js",
		"public/js/form_section.js",
		"public/js/case_path.js",
		"public/js/warranty_claim.js",
	],
	"Maintenance Schedule": "public/js/maintenance_schedule.js",
	"Purchase Order": "public/js/purchase_order.js",
	"Buying Settings": "public/js/buying_settings.js",
	"Supplier Group": "public/js/supplier_group.js",
	"Supplier": "public/js/supplier.js",
	"Task": ["public/js/form_section.js", "public/js/case_path.js", "public/js/task.js"],
	"Geolocation Settings": "public/js/geolocation_settings.js",
	"Supplier Quotation": [
		"public/js/supplier_quotation.js",
		"public/js/supplier_quotation_apply.js",
	],
}
doctype_list_js = {
	"Customer": "public/js/customer_list.js",
	"Delivery Note": "public/js/delivery_note_list.js",
	"Issue": "public/js/issue_list.js",
	"Purchase Order": "public/js/purchase_order_list.js",
	"Sales Order": "public/js/sales_order_list.js",
	"Warranty Claim": "public/js/warranty_claim_list.js",
	"Task": "public/js/task_list.js",
}
doctype_tree_js = {"Issue Type": "public/js/issue_type_tree.js"}

after_install = [
	"hub_erp.site_defaults.site_defaults.apply_site_defaults",
	"hub_erp.item_suppliers.apply.apply_item_suppliers",
	"hub_erp.barcodes.apply.apply_barcodes",
	"hub_erp.purchasing.apply.apply_purchasing",
	"hub_erp.spec_attributes.apply.apply_spec_attributes",
	"hub_erp.supplier_pi.apply.apply_supplier_pi",
	"hub_erp.service.review.apply.apply_review",
	"hub_erp.service.apply.apply_service_fields",
	"hub_erp.search.indexes.apply_search_indexes",
	"hub_erp.service.desk.apply.apply_service_desk",
	"hub_erp.typed_attachments.apply.apply_typed_attachments",
	"hub_erp.shop.apply.apply_shop",
	"hub_erp.integration_request.custom_fields.apply_integration_request_fields",
	"hub_erp.shipping.apply.apply_shipping",
	"hub_erp.price_floor.apply.apply_price_floor",
	"hub_erp.tax_service.apply.apply_tax_service",
	"hub_erp.shipping_percent.apply.apply_shipping_percent",
	"hub_erp.geolocation.apply.apply_geolocation",
	"hub_erp.state_list.load.apply_state_list",
	"hub_erp.workflow_guards.apply.apply_workflow_guards",
	"hub_erp.navigation.apply.apply_navigation",
	"hub_erp.branding.brand_fields.apply_brand_fields",
	"hub_erp.traces.apply.apply_monitor",
]
after_migrate = [
	"hub_erp.site_defaults.site_defaults.apply_site_defaults",
	"hub_erp.item_suppliers.apply.apply_item_suppliers",
	"hub_erp.barcodes.apply.apply_barcodes",
	"hub_erp.purchasing.apply.apply_purchasing",
	"hub_erp.spec_attributes.apply.apply_spec_attributes",
	"hub_erp.supplier_pi.apply.apply_supplier_pi",
	"hub_erp.service.review.apply.apply_review",
	"hub_erp.service.apply.apply_service_fields",
	"hub_erp.search.indexes.apply_search_indexes",
	"hub_erp.service.apply.seed_service",
	"hub_erp.service.desk.apply.apply_service_desk",
	"hub_erp.typed_attachments.apply.apply_typed_attachments",
	"hub_erp.shop.apply.apply_shop",
	"hub_erp.integration_request.custom_fields.apply_integration_request_fields",
	"hub_erp.shipping.apply.apply_shipping",
	"hub_erp.price_floor.apply.apply_price_floor",
	"hub_erp.tax_service.apply.apply_tax_service",
	"hub_erp.shipping_percent.apply.apply_shipping_percent",
	"hub_erp.geolocation.apply.apply_geolocation",
	"hub_erp.state_list.load.apply_state_list",
	"hub_erp.workflow_guards.apply.apply_workflow_guards",
	"hub_erp.navigation.apply.apply_navigation",
	"hub_erp.access.module_access.apply_to_all_users",
	"hub_erp.branding.brand_fields.apply_brand_fields",
	"hub_erp.traces.apply.apply_monitor",
	"hub_erp.ai_agents.agent_records.sync_from_hooks",
]

global_search_doctypes = {"Default": [{"doctype": "RMA"}, {"doctype": "Warranty Claim"}]}

scheduler_events = {
	"cron": {
		"*/10 * * * *": ["hub_erp.shipping.partner_send.retry_due"],
		"* * * * *": [
			"hub_erp.shared.merged_jobs.move_due_keys",
			"hub_erp.ai_agents.schedule.enqueue_due",
		],
	},
	"hourly": [
		"hub_erp.service.offer_rules.runner.expire_offers",
		"hub_erp.traces.monitor_log.check_size",
		"hub_erp.traces.outside_log.check_size",
	],
	"daily": [
		"hub_erp.usage.job.recompute_usage",
		"hub_erp.ordering.job.make_due_drafts",
		"hub_erp.service.coverage.restamp_all",
		"hub_erp.shop.guest.cleanup.delete_stale_shoppers",
		"hub_erp.geolocation.geocoding.address.retry_missing_points",
	],
	"daily_long": [
		"hub_erp.shop.guest.fold.fold_guest_customers",
		"hub_erp.traces.ship.ship",
	],
}

on_session_creation = ["hub_erp.shop.guest.claim.claim_guest_orders"]

hub_erp_service_history = [
	"hub_erp.service.history_sources.stock_moves",
	"hub_erp.service.history_sources.coverage",
	"hub_erp.service.history_sources.installation",
	"hub_erp.service.history_sources.issues",
	"hub_erp.service.history_sources.rmas",
	"hub_erp.service.history_sources.warranty_claims",
	"hub_erp.service.history_sources.visits",
	"hub_erp.service.history_sources.maintenance_visits",
]

add_to_apps_screen = [
	{
		"name": "portal",
		"logo": "/assets/hub_erp/images/app_drawer/portal.svg",
		"title": "Portal",
		"route": "/portal",
		"has_permission": "hub_erp.service.field_service.has_app_permission",
	}
]

standard_portal_menu_items = [
	{"title": "Field Service", "route": "/field-service", "reference_doctype": "Task", "role": "Supplier"},
]

boot_session = [
	"hub_erp.app_drawer.app_brands.extend_boot",
	"hub_erp.maps.tiles.extend_boot",
	"hub_erp.tree_picker.boot.extend_boot",
	"hub_erp.state_list.fields.extend_boot",
]
update_website_context = [
	"hub_erp.maps.tiles.update_website_context",
	"hub_erp.service.field_service.add_field_service_row",
	"hub_erp.navigation.portal_menu.update_website_context",
]
override_whitelisted_methods = {
	"frappe.desk.search.search_link": "hub_erp.search.router.search_link",
	"frappe.desk.search.search_widget": "hub_erp.search.router.search_widget",
	"frappe.apps.get_apps": "hub_erp.app_drawer.app_brands.get_branded_apps",
	"erpnext.accounts.doctype.payment_request.payment_request.make_payment_request": "hub_erp.shop.payment.make_payment_request",
	"erpnext.selling.doctype.sales_order.sales_order.make_delivery_note": "hub_erp.shipping.manual_note.make_delivery_note",
	"webshop.webshop.shopping_cart.cart.place_order": "hub_erp.shop.guest.checkout.place_order",
	"webshop.webshop.api.get_product_filter_data": "hub_erp.shop.search.get_product_filter_data",
	"webshop.templates.pages.product_search.search": "hub_erp.shop.search.search",
	"frappe.www.login.login_via_key": "hub_erp.front_door.sign_in_link.login_via_key",
	"frappe.integrations.doctype.geolocation_settings.geolocation_settings.autocomplete": "hub_erp.geolocation.autocomplete.frappe_search.autocomplete",
}

override_doctype_class = {
	"Payment Request": "hub_erp.shop.payment.PaymentRequest",
	"PayPal Settings": "hub_erp.shop.paypal_nvp.HubPayPalSettings",
	"Issue Type": "hub_erp.service.issue_type_tree.IssueTypeTree",
}
web_include_js = [
	"/shop_script_messages.js",
	"hub_data.bundle.js",
	_asset("js/shop_grid_view.js"),
	_asset("js/address_autocomplete.js"),
	_asset("js/state_select.js"),
	_asset("js/guest_checkout.js"),
	_asset("js/cart_address_state.js"),
	_asset("js/shop_drawing_cards.js"),
	"shop_grid.bundle.js",
	_asset("js/search/search_box.js"),
	_asset("js/shop_finished_good_filter.js"),
	"map_tiles.bundle.js",
	_asset("js/ask_ai.js"),
]
webform_include_js = {"Address": "public/js/address_web_form.js"}
website_route_rules = [
	{"from_route": "/parts-diagram/<path:finished_good>", "to_route": "parts_diagram"},
	{"from_route": "/field-service/<path:job>", "to_route": "field-service"},
]
page_renderer = [
	"hub_erp.service.contractors.money_page.ContractorMoneyPage",
	"hub_erp.front_door.sign_in_page.CompanySignInPage",
]
web_include_css = [
	_asset("css/shop_finished_good_filter.css"),
	_asset("css/shop_grid.css"),
	"/hub_web_theme.css",
	_asset("css/ask_ai.css"),
]

extend_bootinfo = [
	"hub_erp.external_apps.apps.extend_boot",
	"hub_erp.service.chatwoot_tab.extend_boot",
	"hub_erp.layout_menu.groups.extend_boot",
	"hub_erp.search.boot.extend_boot",
	"hub_erp.ask_first.questions.extend_boot",
	"hub_erp.item_explorer.boot.extend_boot",
]

layout_menu_groups = {"Sales Order": "hub_erp.shipping.layouts.point_tab_groups"}

override_doctype_dashboards = {
	"Item": "hub_erp.exploded_view.dashboard.extend_item_dashboard",
	"Issue": ["hub_erp.service.claims.issue_dashboard"],
	"Warranty Claim": ["hub_erp.service.visits.claim_dashboard"],
	"Task": ["hub_erp.service.contractors.offers.task_dashboard"],
}

extend_doctype_class = {
	"File": [
		"hub_erp.exploded_view.pdf_file.PdfWithTextInFront",
		"hub_erp.s3.local_copies.DropsLocalCopy",
		"hub_erp.s3.repost_files.KeepsRepostDataLocal",
	],
	"Assignment Rule": ["hub_erp.service.offer_rules.offer_rule.OfferInTurn"],
	"Workflow": ["hub_erp.workflow_guards.guarded_workflow.GuardedWorkflow"],
	"Shipping Rule": ["hub_erp.shipping_percent.percent_shipping_rule.PercentShippingRule"],
}

code_only_modules = {"Hub ERP": ["Stock", "Quality Management", "Setup", "System"]}

app_include_css = [
	_asset("css/hub_page.css"),
	"/hub_desk_theme.css",
	_asset("css/ask_ai.css"),
	_asset("css/list_search.css"),
]
app_include_js = [
	"hub_data.bundle.js",
	_asset("js/search/search_box.js"),
	_asset("js/search/list_search.js"),
	_asset("js/sign_out_fan_out.js"),
	_asset("js/hide_frappe_links.js"),
	_asset("js/payment_schedule_dialog.js"),
	_asset("js/typed_attachments.js"),
	_asset("js/scan_to_open.js"),
	_asset("js/scan_camera_button.js"),
	_asset("js/phone_control.js"),
	_asset("js/state_box.js"),
	_asset("js/state_forms.js"),
	"tree_picker.bundle.js",
	_asset("js/address_autocomplete.js"),
	"address_map_view.bundle.js",
	"map_tiles.bundle.js",
	"item_explorer_bom_box.bundle.js",
	_asset("js/layout_menu_groups.js"),
	_asset("js/ask_ai.js"),
]

before_request = [
	"hub_erp.traces.calls.note_auth",
	"hub_erp.s3.object_acl.install",
	"hub_erp.supplier_pi.no_price_insert.install",
	"hub_erp.shop.group_stock.install",
	"hub_erp.shop.listing.install",
	"hub_erp.shop.guest.visitor_party.install",
	"hub_erp.ai_agents.own_rights.install",
]
before_job = [
	"hub_erp.s3.object_acl.install",
	"hub_erp.supplier_pi.no_price_insert.install",
	"hub_erp.shop.group_stock.install",
	"hub_erp.shop.listing.install",
	"hub_erp.shop.guest.visitor_party.install",
	"hub_erp.ai_agents.own_rights.install",
]

has_permission = {"*": "hub_erp.ai_agents.own_rights.has_permission"}
permission_query_conditions = {"*": "hub_erp.ai_agents.own_rights.permission_query_conditions"}
auth_hooks = ["hub_erp.ai_agents.run_note.check_request"]

# The one search box of a list also finds the customers of a phone number, typed any way (search/list_search.py).
hub_erp_list_search_parts = {"Customer": ["hub_erp.service.customer_360.customers_by_phone"]}

hub_erp_tax_providers = {"Avalara": "hub_erp.tax_service.providers.avalara.Avalara"}

hub_erp_tracking_providers = {
	"EasyPost": "hub_erp.shipping.tracking.providers.easypost.EasyPost",
	"FedEx": "hub_erp.shipping.tracking.providers.fedex.FedEx",
}

hub_erp_integration_retry = {
	"Partner send": "hub_erp.shipping.partner_send.retry",
	"Partner cancel": "hub_erp.shipping.partner_send.retry",
}

hub_erp_address_services = {
	"Geoapify": "hub_erp.geolocation.providers.geoapify.Geoapify",
	"LocationIQ": "hub_erp.geolocation.providers.locationiq.LocationIQ",
	"HERE": "hub_erp.geolocation.providers.here.Here",
	"Nominatim": "hub_erp.geolocation.providers.nominatim.Nominatim",
}
