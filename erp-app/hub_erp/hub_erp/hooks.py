# License: MIT

app_name = "hub_erp"
app_title = "Hub ERP"
app_publisher = "Hub Core"
app_description = (
	"The ERP side of the Hub: the ERP as the front door, the Person id, the Hub's API user, and site setup"
)
app_email = ""
app_license = "mit"

# Purchasing (purchasing/) puts custom fields on the ERP's Contact, Purchase Order and Buying Settings, and
# its list script must load after the ERP's own, so the ERP installs first. The shop (shop/) overrides Webshop's
# Payment Request class and search, and the framework lets the app that comes last in the installed apps win, so
# Webshop and the Payments app it sits on install first too.
required_apps = ["erpnext", "payments", "webshop"]

# The company app sets its own values in its hooks.py, under these keys (see docs/erp-app/company-hooks.md):
#   hub_erp_roles          the roles that may sign in to the Hub (front_door/setup.py)
#   hub_erp_client_id      the name of the Hub's OAuth Client (front_door/setup.py)
#   hub_erp_client_name    the OAuth Client's app name, the Hub's name (front_door/setup.py)
#   hub_erp_email_account  the name of the outgoing Email Account (front_door/email.py)
#   hub_erp_company        the setup wizard's answers: the Company and the site's region (site_setup/)
#   hub_erp_setup_steps    the company app's own setup steps, run after hub_erp's (site_setup/run.py)
#   hub_erp_agent_rights   the functions that name the first rights of the AI agents' roles, given once (ai_agents/first_rights.py)
#   hub_erp_module_access  the modules each role shows (access/module_access.py); none: users' modules are left alone
#   hub_erp_first_name_usernames  True: a new user's username is their first name (usernames/)
#   hub_erp_hide_contractor_hours  True: Field Service's Finish form has no "Hours on site" for a contractor, as when the
#                         company pays a flat rate (service/contractors/portal.py)
#   hub_erp_external_apps  the apps the drawer opens in a frame inside the ERP (external_apps/)
#   hub_erp_order_exclusions  the functions that leave parts out of the ordering job's drafts, called once per run (ordering/exclusions.py)
#   hub_erp_partner_send  the functions that send a Partner point's reserved lines to its partner (shipping/partner_send.py);
#                         none: nothing is sent
#   hub_erp_partner_cancel  the functions that cancel a partner send (a draft Delivery Note) at its partner
#                         (shipping/partner_send.py)
#   hub_erp_carrier_transporters  the company's carrier texts, each with its Transporter, for the shipped step
#                         (shipping/shipped.py)
#   hub_erp_integration_retry  the retry of each Integration Request Service, for the Retry button
#                         (integration_request/retry.py); hub_erp's own are named below
#   hub_erp_service_history  the functions that add events to a unit's Service History (service/history.py); hub_erp's own
#                         are named below
#   hub_erp_tax_providers  the tax services Tax Service Settings offers, a name and the dotted path of a `TaxProvider` class
#                         (tax_service/registry.py); hub_erp's own is named below
#   hub_erp_tracking_providers  the services that give a parcel's live status, a name and the dotted path of a
#                         `TrackingProvider` class (shipping/tracking/registry.py); hub_erp's own are named below
#   hub_erp_role_choices  the functions that return the company's role choices, which replace Hub Core's rows by key: the
#                         roles each Hub Core screen or action uses (access/choices.py)
#   hub_erp_address_services  the address services Geolocation Settings offers, for suggestions and geocoding, a name
#                         and the dotted path of an `AddressService` class (geolocation/registry.py); hub_erp's own are
#                         named below
#   hub_erp_ask_first      the questions a person answers before a Hub Core action runs, by the action's name: the framework
#                         dialog fields, each with an optional `options_method` (ask_first/, public/js/data/ask_first.js)
#   hub_erp_state_fields   the State / Province boxes, each with where its country comes from (state_list/fields.py);
#                         hub_erp's own are named below
#   hub_erp_sign_in_page   the company's own sign-in page at /login: its `script` and `style` (front_door/sign_in_page.py);
#                         none: the framework's own /login

# The "Login with email link" email carries `/signin?key=...`, not the framework's own `/api/method/...` address
# (front_door/sign_in_link.py, and the email template in templates/emails/). The redirect sends the visitor,
# key and all, to the framework's `login_via_key`, so the framework checks the key and does the redirect after sign-in.
# The old address works as before. A 302, so no browser keeps it. The framework's `login_via_key` is overridden below,
# so a person whose role has a home page lands there after the link, as after a password.
# `contractor_offer_links(doc)` gives a Notification on a contractor's Assignment Offer the signed Accept and Decline links
# (service/contractors/offer_link.py).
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
	# The Accept and Decline links of a contractor's offer email (service/contractors/offer_link.py).
	{
		"source": "/contractor-offer",
		"target": "/api/method/hub_erp.service.contractors.offer_pages.open_offer",
		"redirect_http_status": 302,
		"forward_query_parameters": True,
	},
]

# The one list of State / Province boxes (state_list/fields.py, docs/erp-app/state-province.md): each DocType's state field and where
# its country comes from, a field of the same document (the form's, or the same table row's) or "System Settings" for the
# site's country (a Warehouse has no country field). The Desk turns each box into the drop-down (public/js/state_forms.js),
# and each DocType below gets the save check (`doc_events`, after it). Another app adds its own rows under the same key in its
# own hooks.py, and the save check in its own `doc_events`; for the same DocType and field the last installed app wins, and a
# blank country takes the row out.
hub_erp_state_fields = {
	"Address": {"state": "country"},
	"Lead": {"state": "country"},
	"Opportunity": {"state": "country"},
	"Tax Rule": {"billing_state": "billing_country", "shipping_state": "shipping_country"},
	"Warehouse": {"state": "System Settings"},
	# The framework's own settings of the Contact Us page. Its country is plain text, so the list and the check work when it names a Country.
	"Contact Us Settings": {"state": "country"},
}

# Every user gets a Person id (front_door/person_id.py). The username rule runs before the framework's own `validate`;
# the module-access rule runs after the framework copies a Role Profile's roles into the user.
doc_events = {
	"User": {
		"before_validate": [
			"hub_erp.front_door.person_id.give_person_id",
			"hub_erp.usernames.apply.give_username",
		],
		"validate": "hub_erp.access.module_access.set_blocked_modules",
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
		# After Webshop's own `on_update`, which unpublishes the Website Item of a disabled Item (shop/catalog_rule.py).
		"on_update": "hub_erp.shop.catalog_rule.on_item_update",
	},
	# An Address whose text changed gets its point from the address services in a merged job (geolocation/geocoding/address.py).
	"Address": {"on_update": "hub_erp.geolocation.geocoding.address.queue_geocode"},
	# The theme's Accent and Gray go together; an accent that looks like the problem color is saved with a warning
	# (branding/brand_fields.py).
	"Website Settings": {"validate": "hub_erp.branding.brand_fields.validate_theme"},
	# The tile setting rides in each user's cached Desk boot, which a save of the settings drops (maps/tiles.py).
	# A service row that needs an API key and has none is refused (geolocation/settings_check.py).
	"Geolocation Settings": {
		"validate": "hub_erp.geolocation.settings_check.validate",
		"on_update": "hub_erp.maps.tiles.clear_boot",
	},
	"Item Price": {
		"on_update": "hub_erp.shop.catalog_rule.on_price_change",
		"after_delete": "hub_erp.shop.catalog_rule.on_price_change",
	},
	# A picture attached to an Item gets a small version for the Item Explorer's grid, made in a background job, and
	# it follows the File when it turns private or public or is deleted (item_explorer/thumbnails.py).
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
		# The partner decides first: an order whose partner send the partner may hold is not cancelled until it is cancelled there.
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
		# How many partner sends the order has, for its Partner menu (shipping/partner_send.py), and whether it ships through
		# its pick sheet, which hides Ship items (shipping/manual_note.py).
		"onload": [
			"hub_erp.shipping.partner_send.partner_notes_count",
			"hub_erp.shipping.manual_note.show_flow",
		],
	},
	# Update Items saves each line before the order: a free line's stock quantity raised after an approved submit needs the
	# Warranty Approver Role (service/warranty_gate.py). It changes and deletes a line before the order saves too, so a line
	# the partner holds keeps its quantity and stays here (shipping/partner_send.py).
	"Sales Order Item": {
		"before_update_after_submit": [
			"hub_erp.service.warranty_gate.check_raised_free_line",
			"hub_erp.shipping.partner_send.check_held_line_change",
		],
		"on_trash": "hub_erp.shipping.partner_send.check_held_line_delete",
	},
	# A failed Integration Request whose service names a retry (`hub_erp_integration_retry` below) shows Retry
	# (integration_request/retry.py).
	"Integration Request": {"onload": "hub_erp.integration_request.retry.show_retry"},
	# The price floor (price_floor/): a Price List with a Floor Price List stops a line priced below the item's price on the floor list.
	# The tax service (tax_service/): a document with a row on the Tax Account gets its tax from the provider.
	"Quotation": {
		"validate": [
			"hub_erp.price_floor.check.check_floor",
			"hub_erp.tax_service.estimate.set_tax",
		],
	},
	"Stock Reservation Entry": {"on_change": "hub_erp.shipping.orders.on_reservation_change"},
	# A payment moves the order's or its invoice's paid state without saving either, so these restage it (Awaiting payment).
	# A payment link for an order or invoice with "Tax not checked" is refused (tax_service/payment_gate.py).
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
	# A partner send is a draft Delivery Note: its lines stay while the partner has them, it is neither deleted nor
	# discarded but by Cancel at partner, and when the partner ships part, the rest becomes a new draft note
	# (shipping/partner_send.py).
	"Delivery Note": {
		"validate": [
			"hub_erp.shipping.payment_hold.check_paid",
			"hub_erp.service.billing.set_warranty_expense_account",
			"hub_erp.shipping.partner_send.check_partner_note",
		],
		"before_submit": "hub_erp.shipping.scan.check_scanned",
		# The RMA's hook is first: a replacement unit takes the old unit's coverage before the sale looks for one to make.
		"on_submit": [
			"hub_erp.service.rma.events.on_delivery_note_submit",
			"hub_erp.service.sales.on_delivery_note_submit",
			"hub_erp.service.billing.on_shipment_submit",
			"hub_erp.shipping.partner_send.make_backorder",
		],
		"before_discard": "hub_erp.shipping.partner_send.check_note_discard",
		# Read before the ERP's own on_cancel drops the serial and batch bundles of the lines.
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
		# The report to the tax service is first: a refused call stops the submit before the other hooks make records.
		"on_submit": [
			"hub_erp.tax_service.reporting.report_submit",
			"hub_erp.service.sales.on_sales_invoice_submit",
			"hub_erp.service.rma.events.on_sales_invoice_submit",
			"hub_erp.service.billing.on_shipment_submit",
		],
		# Read before the ERP's own on_cancel drops the serial and batch bundles of the lines.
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
	# A new Warranty Approver Role gets its rights on the claim's override at once (access/override_rights.py).
	"Support Settings": {"on_update": "hub_erp.access.override_rights.on_support_settings_update"},
	# The ERP's own visit closes a claim with no hooks; this resolves its Issue afterwards (service/claims.py).
	"Maintenance Visit": {"on_submit": "hub_erp.service.claims.on_maintenance_visit_submit"},
	"Installation Note": {
		"on_submit": "hub_erp.service.installation.on_installation_note_submit",
		"on_cancel": "hub_erp.service.installation.on_installation_note_cancel",
	},
	# The rule that sends a Needs a Person visit to a dispatcher stays turned off: the app runs it (service/contractors/dispatcher_rule.py).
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
	# A contractor job's Purchase Invoice needs the job approved, and is one per job, on every route (service/contractors/purchase_invoice.py).
	"Purchase Invoice": {"validate": "hub_erp.service.contractors.purchase_invoice.check_purchase_invoice"},
	"Timesheet": {"before_validate": "hub_erp.service.visits.default_billable"},
	"*": {
		# A Workflow's two Hub Core boxes (workflow_guards/): "Enforce Only Allow Edit For on the server" refuses a change by
		# a user who may not edit the state, and "Submit only through the Workflow" holds a plain Submit to its transitions.
		"before_validate": [
			"hub_erp.workflow_guards.edit_guard.refuse_edit_outside_allow_edit",
			# Every phone field of every DocType is saved in one form (phone/hook.py). After the guard above, which compares what the
			# user sent with the saved record, so a number this hook rewrites is not read as the user's change.
			"hub_erp.phone.hook.clean_phone_numbers",
		],
		"before_submit": "hub_erp.workflow_guards.submit_guard.refuse_skipped_submit",
		"on_update": [
			# After the framework's own attach hook, and before the Version is written: the Exploded View puts back the Drawing
			# (PDF) it hid from that hook.
			"hub_erp.hub_erp.doctype.exploded_view.exploded_view.show_drawing",
			# A record whose DocType has an "Offer in Turn" Assignment Rule starts its offers (service/offer_rules/runner.py).
			"hub_erp.service.offer_rules.runner.on_update",
		],
	},
}
# A state or province is kept to the ISO 3166-2 list, as its code, on each DocType of `hub_erp_state_fields` above
# (state_list/validate.py). The names start with `_`, so the framework does not read them as hooks.
for _doctype in hub_erp_state_fields:
	doc_events.setdefault(_doctype, {})["validate"] = "hub_erp.state_list.validate.check_states"

# The desk's "Cancel All" dialog of a Delivery Note or Sales Invoice leaves out the Warranty Coverage it made: a
# coverage needs a void reason, and the document's own `on_cancel` above voids it with one.
auto_cancel_exempted_doctypes = ["Warranty Coverage"]

# Purchasing (purchasing/): the Supplier Quotation form gets an "Apply" button for a supplier's PI, the
# Purchase Order form gets a "Send to supplier" button, and the list and form show "Sent" for a draft that
# was sent. The framework loads a DocType's list script from each app in install order, so this one runs after
# the ERP's and wraps its indicator; the custom fields are made by `after_install` and `after_migrate` below.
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
# The Tree view of Issue Type asks for a new type's name (public/js/issue_type_tree.js, service/issue_type_tree.py).
doctype_tree_js = {"Issue Type": "public/js/issue_type_tree.js"}

# Each `after_install` and `after_migrate` entry below sets up its own area's fields and defaults. The service's seeds
# (`service.apply.seed_service`) need the ERP's setup wizard to have run, so only `after_migrate` runs them here; on a
# new site, site setup runs them right after the wizard (site_setup/run.py).
# The records made once from the role choices (the review Workflows, the Service Desk Workspace, the draft-PO Notification)
# are not made in `after_install`: the company app, whose rows they read, installs after hub_erp. Site setup makes them
# (docs/erp-app/access.md).
# `bench migrate` also applies the module map to existing users, so a change to `hub_erp_module_access` reaches them without a save.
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
]

# The supplier's PI (supplier_pi/) is a Supplier Quotation with a `purchase_order`. Its `validate` runs after the ERP's own, so it checks the lines last.

# Intake and order (service/claims.py), and the warranty gate (service/warranty_gate.py).
# The gate's `validate` hooks refuse a free line that the coverage does not cover, unless the approver role ticked the claim's Coverage Override.
# SLA tracking is turned on by setup, and once more by `patches.txt` for a site that had the service side before.

# RMA (service/rma/): a return with a line per unit. The `doc_events` tell each line when the drafts it made are submitted or cancelled.

# Each AI agent is a user of its own (ai_agents/). Its draft Warranty Claim or Task waits in "Proposed" for a person (service/review/).

# The visit (service/visits.py) is the ERP's Task. A claim cannot be Cancelled while a Task of it is open, and a Timesheet row on it is billable unless the claim's labor is covered.

# Contractors (service/contractors/): a Supplier in the contractor group, with its area, skills and labor pricing.
# An "Offer in Turn" Assignment Rule can offer a visit to one contractor at a time (service/offer_rules/, service/contractors/offers.py). The hourly job below expires an offer past its reply time and moves on.

# The Case path bar (service/case_path.py, public/js/case_path.js) shows where a record stands in its case, and the next step.

# Parts and billing (service/billing.py). A Delivery Note or Sales Invoice line that is free under the warranty posts its cost to the Warranty Expense Account.

# A retiring part is an Item with Allow Purchase off (retiring/). The usage and ordering jobs below leave it, and one past its End of Life, alone.

# The ship queue (shipping/): each submitted Sales Order has a stage, worked out from the ERP's own records and never set by hand.
# Each line of a Sales Order goes to a Fulfillment Point on save (shipping/fulfillment_points.py); each point has its own tabs,
# and the stage is worked out for each point's lines (shipping/orders.py). A point's warehouse fills the draft order's lines
# (shipping/point_warehouses.py). A Pickup point's pick sheet waits for Hand over, which submits it (shipping/actions.py).
# An order the customer must pay first waits in Awaiting payment until a Payment Request or Payment Entry pays it (shipping/stage.py).
# The Delivery Note and Sales Invoice (Update Stock) `validate` hook refuses a shipment of such an order until it is paid (shipping/payment_hold.py).
# The Delivery Note `before_submit` hook refuses a submit until every stock line of a pick sheet is scanned (shipping/scan.py).
# The Short button on a pick sheet line (shipping/short.py) unreserves the line, submits a Material Issue and follows Stock Settings.
# A Pick List in the ERP's Scan Mode keeps the ERP's own check on submit; its finish (shipping/finish.py) submits the list, makes
# the Delivery Note with the ERP's own create_delivery, puts the tracking on it and submits it.
# Stock that comes in reserves itself for the waiting orders, in the background, while Stock Settings > Auto Reserve Stock is on (shipping/auto_reserve.py).
# Every document that adds stock writes Stock Ledger Entries, so one `on_submit` hook on them covers all of them.

# The usage job (usage/) and the ordering job (ordering/) run daily. The ordering job makes draft Purchase Orders from the Item Reorder rows.
# Global Search reads these DocTypes. They are in the default list here, so a site that resets the list keeps them (service/desk/search.py).
global_search_doctypes = {"Default": [{"doctype": "RMA"}, {"doctype": "Warranty Claim"}]}

# The front door of the service side (service/desk/): the Service Desk Workspace and the search flags that let Ctrl+K find a unit, a return, a claim or a customer by number.
#
# The case screen: a Warranty Claim that becomes Closed resolves its Issue when it was the Issue's last open claim (the
# Warranty Claim `on_update` hook above, and `visits.update_claim` for a visit). The two list scripts in `doctype_list_js`
# show the real status of a claim and a Task, and "Proposed" only while a draft waits.
#
# The Customer form shows the Customer 360 summary above its tabs (public/js/customer.js, service/customer_360.py), and the Customer list has a search box for a name, phone, email, serial or order (public/js/customer_list.js).
#
# Coverage (service/) is a Warranty Coverage per unit and source. A sale makes it, a return voids it, and the daily `restamp_all` job puts the Serial No's dates and customer back from it.
scheduler_events = {
	"cron": {
		# Failed partner sends and cancels (Integration Requests) whose next try is due (shipping/partner_send.py).
		"*/10 * * * *": ["hub_erp.shipping.partner_send.retry_due"],
		# The keys of a merged job whose wait for their next try is over (shared/merged_jobs.py).
		"* * * * *": ["hub_erp.shared.merged_jobs.move_due_keys"],
	},
	"hourly": [
		"hub_erp.service.offer_rules.runner.expire_offers",
		# The monitor log is rotated early past its size cap, and the closed ones have a cap too (traces/monitor_log.py).
		"hub_erp.traces.monitor_log.check_size",
	],
	"daily": [
		"hub_erp.usage.job.recompute_usage",
		"hub_erp.ordering.job.make_due_drafts",
		"hub_erp.service.coverage.restamp_all",
		"hub_erp.shop.guest.cleanup.delete_stale_shoppers",
		# An Address no address service answered for is asked again (geolocation/geocoding/address.py).
		"hub_erp.geolocation.geocoding.address.retry_missing_points",
	],
	"daily_long": [
		# Each newer guest Customer of an email is merged into the oldest, a day after its last order (shop/guest/fold.py).
		"hub_erp.shop.guest.fold.fold_guest_customers",
		# The monitor log is rotated, and the site's job spans in the closed ones go to its bucket (traces/ship.py).
		"hub_erp.traces.ship.ship",
	],
}

# Guest checkout (shop/guest/): a guest is signed in as a throwaway Website User, so Webshop's cart, order and payment run unchanged.
# A guest who later signs in with the same email gets the guest orders linked to their account (`on_session_creation`). The daily job deletes shoppers that never ordered; the daily_long fold merges the guest Customers of one email.
on_session_creation = ["hub_erp.shop.guest.claim.claim_guest_orders"]

# Installed base (service/): an Installation Note records where a unit was installed. `hub_erp_service_history` lists the functions that build a unit's history; a company app adds its own.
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

# One way in to Field Service for everyone: the ERP's own portal (`/portal`, its sidebar is the portal menu), with a "Field Service" row
# in that menu. The app drawer's tile opens the portal for those the menu shows that row to (service/field_service.py).
# The desk's own app list reads only an app's first entry here, so this stays the only one.
add_to_apps_screen = [
	{
		"name": "portal",
		"logo": "/assets/hub_erp/images/app_drawer/portal.svg",
		"title": "Portal",
		"route": "/portal",
		"has_permission": "hub_erp.service.field_service.has_app_permission",
	}
]

# A contractor user (service/contractors/contractor_user.py) is a website user with the role Supplier, so the ERP's portal menu
# gets a "Field Service" row for that role. Portal Settings adds the row on migrate (its `sync_menu`); it drops a row whose
# DocType does not exist, so the row names Task, the DocType the page serves. The ERP's own Supplier rows stay. A technician's row
# is not a hook row: the company names the technician role (the `field_service` row of access/choices.py), so
# `service/field_service.add_field_service_row` (below) adds it to the menu, once, for a person with that role.
standard_portal_menu_items = [
	{"title": "Field Service", "route": "/field-service", "reference_doctype": "Task", "role": "Supplier"},
]

# The app drawer (the apps screen and the app switcher) shows the ERP as "ERP" and CRM as "CRM", with the Hub's icons (app_drawer/).
# hub_erp owns `get_apps`. An app that loads later and overrides it replaces hub_erp's (docs/erp-app/app-drawer.md).
# The second boot hook, and the website one below it, put the tile setting of every map in the page's boot (maps/tiles.py).
# The third lists the DocTypes that are trees, for the tree picker (tree_picker/boot.py). The fourth is the list of State /
# Province boxes, for the Desk's drop-down (state_list/fields.py).
boot_session = [
	"hub_erp.app_drawer.app_brands.extend_boot",
	"hub_erp.maps.tiles.extend_boot",
	"hub_erp.tree_picker.boot.extend_boot",
	"hub_erp.state_list.fields.extend_boot",
]
# The first website hook is the tile setting; the second adds a technician's Field Service row to the portal menu; the third
# makes the portal menu show one row for each route.
update_website_context = [
	"hub_erp.maps.tiles.update_website_context",
	"hub_erp.service.field_service.add_field_service_row",
	"hub_erp.navigation.portal_menu.update_website_context",
]
override_whitelisted_methods = {
	# One door for every Link box search (search/router.py, docs/erp-app/search.md): an Item box with no query of its own runs the
	# system's Item search, a DocType with a search rule runs the rule, everything else runs the framework's own search unchanged.
	"frappe.desk.search.search_link": "hub_erp.search.router.search_link",
	"frappe.desk.search.search_widget": "hub_erp.search.router.search_widget",
	"frappe.apps.get_apps": "hub_erp.app_drawer.app_brands.get_branded_apps",
	"erpnext.accounts.doctype.payment_request.payment_request.make_payment_request": "hub_erp.shop.payment.make_payment_request",
	# A Delivery Note made by hand from an order in Ready or Picking is refused: it ships through its pick sheet (shipping/manual_note.py).
	"erpnext.selling.doctype.sales_order.sales_order.make_delivery_note": "hub_erp.shipping.manual_note.make_delivery_note",
	"webshop.webshop.shopping_cart.cart.place_order": "hub_erp.shop.guest.checkout.place_order",
	"webshop.webshop.api.get_product_filter_data": "hub_erp.shop.search.get_product_filter_data",
	"webshop.templates.pages.product_search.search": "hub_erp.shop.search.search",
	"frappe.www.login.login_via_key": "hub_erp.front_door.sign_in_link.login_via_key",
	# The framework's own "New Address" search asks Hub ERP's address services, in their order (geolocation/autocomplete/).
	"frappe.integrations.doctype.geolocation_settings.geolocation_settings.autocomplete": "hub_erp.geolocation.autocomplete.frappe_search.autocomplete",
}

# The shop (shop/) is Webshop made ready to sell parts. Its overrides are the entries in `override_whitelisted_methods` and `override_doctype_class`.
# All of `override_doctype_class` goes in this one dict: a second assignment would replace the first.
# The catalog rule (shop/catalog_rule.py) brings each Item to the rule of Shop Catalog Settings on save; "Publish now" runs it on every Item.
# The finished good filter is off until Shop Finished Good Filter Settings is enabled (shop/finished_good_filter.py).
override_doctype_class = {
	"Payment Request": "hub_erp.shop.payment.PaymentRequest",
	# TODO(paypal-nvp): works around frappe/payments issue #256 / PR #259. Remove this line, shop/paypal_nvp.py and its test when the payments app ships that fix.
	"PayPal Settings": "hub_erp.shop.paypal_nvp.HubPayPalSettings",
	# Issue Type is a tree like Warehouse: the ERP's controller plus the framework's nested set (service/issue_type_tree.py).
	"Issue Type": "hub_erp.service.issue_type_tree.IssueTypeTree",
}
web_include_js = [
	"/shop_script_messages.js",
	# The one door to the server (docs/erp-app/frappe-ui-pages.md, "Getting data"), before the scripts that ask the server.
	"hub_data.bundle.js",
	"/assets/hub_erp/js/shop_grid_view.js",
	# Address suggestions under Address Line 1: Webshop's New Address pop-up and, through `attach`, the guest card (geolocation/).
	"/assets/hub_erp/js/address_autocomplete.js",
	# The State / Province drop-down of the website (state_list/, docs/erp-app/state-province.md), before the scripts that call it: the
	# guest card, and Webshop's New Address pop-up on /cart.
	"/assets/hub_erp/js/state_select.js",
	"/assets/hub_erp/js/guest_checkout.js",
	"/assets/hub_erp/js/cart_address_state.js",
	"/assets/hub_erp/js/shop_drawing_cards.js",
	# The scrolling product list is a Vue bundle: the framework names it by its built (hashed) file. The finished good filter script mounts it.
	"shop_grid.bundle.js",
	# The one search box (docs/erp-app/search.md), for the finished good filter's box.
	"/assets/hub_erp/js/search/search_box.js",
	"/assets/hub_erp/js/shop_finished_good_filter.js",
	# The tiles of every map, from Geolocation Settings (maps/tiles.py).
	"map_tiles.bundle.js",
]
# The Address web form (`/address`) gets the State / Province drop-down of state_select.js (docs/erp-app/state-province.md).
webform_include_js = {"Address": "public/js/address_web_form.js"}
website_route_rules = [
	{"from_route": "/parts-diagram/<path:finished_good>", "to_route": "parts_diagram"},
	# Field Service (www/field_service.py): `/field-service` is the job list, `/field-service/<job>` one job.
	{"from_route": "/field-service/<path:job>", "to_route": "field-service"},
]
# The ERP's Supplier rows "Purchase Orders" (`/purchase-orders`) and "Purchase Invoices" (`/purchase-invoices`) stay in the portal menu as
# they are. For a contractor user the pages they open, and the page of one record under each, are Hub Core's Vue pages
# (service/contractors/money_page.py). A route rule here would lose: the ERP's rules for those addresses come first. A page renderer is
# asked before the framework's own, and answers only for a contractor user.
# The second renderer draws a company's own sign-in page at `/login`, when its app names one in `hub_erp_sign_in_page`
# (front_door/sign_in_page.py, docs/erp-app/sign-in-page.md).
page_renderer = [
	"hub_erp.service.contractors.money_page.ContractorMoneyPage",
	"hub_erp.front_door.sign_in_page.CompanySignInPage",
]
# The last stylesheet is the theme's framework UI kit layer, empty with no Accent and Gray (branding/theme.py, docs/erp-app/brand.md).
web_include_css = [
	"/assets/hub_erp/css/shop_finished_good_filter.css",
	"/assets/hub_erp/css/shop_grid.css",
	"/hub_web_theme.css",
]
# The framework fills `__()`'s dictionary only on Desk. The first script is a page (www/shop_script_messages.js) that hands `__()` the
# translated strings, the Translation list included, of the scripts below it, in the visitor's language (shop/script_messages.py).

# The apps the ERP opens in a frame (`hub_erp_external_apps`, such as Desk) get their own tiles in the same
# drawer, for the users with one of their roles (external_apps/). `extend_bootinfo` runs after the framework reads
# the cached boot, so a change to the list reaches a signed-in user on the next load.
# The second one gives the Customer list the origin of Chatwoot's Desk, for its Dashboard App tab (service/chatwoot_tab.py).
extend_bootinfo = [
	"hub_erp.external_apps.apps.extend_boot",
	"hub_erp.service.chatwoot_tab.extend_boot",
	"hub_erp.layout_menu.groups.extend_boot",
	# The fewest characters of each search rule, for the search boxes (search/boot.py, public/js/search/search_box.js).
	"hub_erp.search.boot.extend_boot",
	# The company's questions before each action, for the ask-first box (ask_first/questions.py, public/js/data/ask_first.js).
	"hub_erp.ask_first.questions.extend_boot",
]

# The saved layouts of a DocType's list that its layout menu shows as submenus: a function for each DocType that returns
# the groups (layout_menu/groups.py, docs/erp-app/layout-menu-groups.md). Each fulfillment point's tabs are one submenu of the
# Sales Order list.
layout_menu_groups = {"Sales Order": "hub_erp.shipping.layouts.point_tab_groups"}

# The Item Explorer (item_explorer/) lists parts with their stock. The BOM form's "Compare with previous version" button opens it in compare mode (`doctype_js` above).

# The Exploded View (exploded_view/) draws a machine with hotspots at its callouts. `get_view` joins them to the BOM lines by the BOM Item field named in Exploded View Settings.
# All of `override_doctype_dashboards` goes in this one dict: a second assignment would replace the first.
override_doctype_dashboards = {
	"Item": "hub_erp.exploded_view.dashboard.extend_item_dashboard",
	"Issue": ["hub_erp.service.claims.issue_dashboard"],
	"Warranty Claim": ["hub_erp.service.visits.claim_dashboard"],
	"Task": ["hub_erp.service.contractors.offers.task_dashboard"],
}

# Typed attachments (typed_attachments/): two Custom Fields on the framework's File, `document_type` (a Link to the list
# `File Document Type`) and `file_language`, made by the `after_install` and `after_migrate` hooks above. The form
# sidebar's "Attach File" asks for them first (public/js/typed_attachments.js, in `app_include_js` below).

# The framework's upload check for JavaScript in a PDF cannot read a PDF that has text in front of its header, as Dyaco's
# drawing PDFs do. The first mixin checks the bytes from the header on (exploded_view/pdf_file.py). The second
# deletes a private file left on the disk by a File the S3 app moved to S3 (s3/local_copies.py). The third keeps a
# Repost Item Valuation's data file on the disk, where the ERP writes it (s3/repost_files.py).
extend_doctype_class = {
	"File": [
		"hub_erp.exploded_view.pdf_file.PdfWithTextInFront",
		"hub_erp.s3.local_copies.DropsLocalCopy",
		"hub_erp.s3.repost_files.KeepsRepostDataLocal",
	],
	# The rule type "Offer in Turn": the framework skips such a rule on a save, and Hub Core runs it (service/offer_rules/offer_rule.py).
	"Assignment Rule": ["hub_erp.service.offer_rules.offer_rule.OfferInTurn"],
	# A Workflow with "Submit only through the Workflow" ticked needs every role on a submit transition to have Submit (workflow_guards/).
	"Workflow": ["hub_erp.workflow_guards.guarded_workflow.GuardedWorkflow"],
	# A Shipping Rule band with a Shipping % charges that percent of the net total (shipping_percent/).
	"Shipping Rule": ["hub_erp.shipping_percent.percent_shipping_rule.PercentShippingRule"],
}

# One module, "Hub ERP", holds every DocType, page and report. The framework's `code_only_modules` puts its screens inside the ERP's own sidebars (navigation/).
code_only_modules = {"Hub ERP": ["Stock", "Quality Management", "Setup", "System"]}

# The pack flow opens a pick sheet by its scanned number: a scanner anywhere in the Desk (public/js/scan_to_open.js) or
# the camera button in a phone's page header (public/js/scan_camera_button.js, in `app_include_js` below).
# Desk scripts. The sign-out script loads each framed app's sign-out page in a hidden frame before the ERP
# signs the user out (see docs/erp-app/external-apps.md). The other hides the framework's own links (About, Frappe
# Support, documentation); site setup hides the Help menu rows (help_menu/). See docs/erp-app/frappe-links.md. The BOM box
# bundle is the BOM box of the Item Explorer page and of the item picker (docs/erp-app/item-explorer.md).
# The second stylesheet is the Desk theme, empty with no Accent and Gray, so the framework's own look stays (branding/theme.py,
# docs/erp-app/brand.md). It is a page made for each request, not a file: it carries the site's scales.
# The third is the Ask AI side panel's layout (public/js/ask_ai.js below, docs/erp-app/ask-ai/index.md).
app_include_css = [
	"/assets/hub_erp/css/hub_page.css",
	"/hub_desk_theme.css",
	"/assets/hub_erp/css/ask_ai.css",
]
app_include_js = [
	# The one door to the server and the one store of kept answers (docs/erp-app/frappe-ui-pages.md, "Getting data"), before every
	# script that asks the server.
	"hub_data.bundle.js",
	# The one search box of the Desk (docs/erp-app/search.md), before the scripts that use it.
	"/assets/hub_erp/js/search/search_box.js",
	"/assets/hub_erp/js/sign_out_fan_out.js",
	"/assets/hub_erp/js/hide_frappe_links.js",
	# HACK(payreq-pencil): the ERP's payment schedule picker sets in_place_edit false, so the framework shows a pencil that
	# opens a broken row editor. Remove this line and the file when the ERP fixes make_payment_request_with_schedule.
	"/assets/hub_erp/js/payment_schedule_dialog.js",
	"/assets/hub_erp/js/typed_attachments.js",
	"/assets/hub_erp/js/scan_to_open.js",
	"/assets/hub_erp/js/scan_camera_button.js",
	# The framework's own Phone control (country picker and number box) on every Data field with the option Phone, in a Desk form (phone/).
	"/assets/hub_erp/js/phone_control.js",
	# The State / Province drop-down (state_list/, docs/erp-app/state-province.md): the one helper, then the forms and Quick Entry dialogs
	# of every DocType of `hub_erp_state_fields`, which reach the browser in the boot.
	"/assets/hub_erp/js/state_box.js",
	"/assets/hub_erp/js/state_forms.js",
	# A tree under every Link field of a form whose list is a tree (and every Table MultiSelect that links to one), in place of the flat list (tree_picker/, docs/erp-app/tree-picker.md).
	"tree_picker.bundle.js",
	# Address suggestions under every Address Line 1 box of a form, quick entry or dialog (geolocation/).
	"/assets/hub_erp/js/address_autocomplete.js",
	# The framework's Map view for a DocType whose place is its Address, called by the Client Scripts Map Settings makes (maps/).
	"address_map_view.bundle.js",
	# The tiles of every map, from Geolocation Settings (maps/tiles.py).
	"map_tiles.bundle.js",
	"item_explorer_bom_box.bundle.js",
	# Submenus in a list's layout menu, for the DocTypes listed in `layout_menu_groups` above (layout_menu/).
	"/assets/hub_erp/js/layout_menu_groups.js",
	# The Ask AI button in each page's top bar and its side panel, with CopilotKit's chat and no backend (docs/erp-app/ask-ai/index.md).
	"/assets/hub_erp/js/ask_ai.js",
]

# The S3 app sends no object ACL, with an upload or on its own (s3/object_acl.py), and it does nothing without the S3 app.
# The framework serves hooks from its Redis cache, so these hooks run in every request and job. `bench execute` runs neither, so site setup calls `install()` itself.
# The same hooks install supplier_pi/no_price_insert.py, shop/group_stock.py, shop/listing.py, shop/guest/visitor_party.py
# and ai_agents/own_rights.py (no shared record counts for an AI agent user).
# traces/calls.py notes in the monitor line of an API method call how the caller signed in (an API key, OAuth, a Desk
# session or none), from the request's headers only, so Traces keeps the calls from outside the Desk.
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

# An AI agent user may do only what its own roles allow: the framework's automatic roles `All` and `Desk User` give it nothing
# (ai_agents/own_rights.py, docs/erp-app/ai-agent-rights/own-roles.md). Every other user is not touched.
has_permission = {"*": "hub_erp.ai_agents.own_rights.has_permission"}
permission_query_conditions = {"*": "hub_erp.ai_agents.own_rights.permission_query_conditions"}

# The tax service (tax_service/): Tax Service Settings names a provider, and each company has a row with its own login and Tax Account. A
# Quotation, Sales Order or Sales Invoice of a company whose row is on, with a row on that account, gets the provider's tax in the row (the `validate` hooks above); with "Report sales to the tax service" on,
# a Sales Invoice is committed on submit, voided on cancel, and a credit note refunded. Another app adds a provider by listing its class
# under the same key in its own hooks.py.
hub_erp_tax_providers = {"Avalara": "hub_erp.tax_service.providers.avalara.Avalara"}

# Tracking (shipping/tracking/, docs/erp-app/tracking/index.md): the live status of a parcel for the Tracking card on the Delivery
# Note and for an AI agent (`hub_erp.shipping.tracking.api.track`). Tracking Settings offers the listed providers, and its Tracking
# Services table holds each one's keys and the order they are asked in. EasyPost (USPS, UPS, FedEx, DHL) and FedEx (FedEx only)
# answer when the table has a row with their keys; without one, the answer is the carrier's link only. Another app adds a provider
# by listing its class under the same key in its own hooks.py.
hub_erp_tracking_providers = {
	"EasyPost": "hub_erp.shipping.tracking.providers.easypost.EasyPost",
	"FedEx": "hub_erp.shipping.tracking.providers.fedex.FedEx",
}

# Retry on the framework's Integration Request (integration_request/): each service that is tried again names the function that
# retries one of its requests. Hub Core's partner send and cancel (shipping/partner_send.py) send or cancel the note again
# under the same reference. Another app adds its service under the same key in its own hooks.py.
hub_erp_integration_retry = {
	"Partner send": "hub_erp.shipping.partner_send.retry",
	"Partner cancel": "hub_erp.shipping.partner_send.retry",
}

# Geolocation (geolocation/): the Address services table of Geolocation Settings lists these services in the order they are
# asked, for the suggestions under address boxes and, with "Geocode addresses" on, for each Address's point (the Address
# `on_update` hook above); when one does not answer, the next is used. Geoapify and LocationIQ suggest and geocode; HERE and a
# self-hosted Nominatim geocode. Another app adds a service by listing its class under the same key in its own hooks.py.
hub_erp_address_services = {
	"Geoapify": "hub_erp.geolocation.providers.geoapify.Geoapify",
	"LocationIQ": "hub_erp.geolocation.providers.locationiq.LocationIQ",
	"HERE": "hub_erp.geolocation.providers.here.Here",
	"Nominatim": "hub_erp.geolocation.providers.nominatim.Nominatim",
}
