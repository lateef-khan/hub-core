# License: MIT

app_name = "hub_erp"
app_title = "Hub ERP"
app_publisher = "Hub Core"
app_description = (
	"The ERP side of the Hub: ERPNext as the front door, the Person id, the Hub's API user, and site setup"
)
app_email = ""
app_license = "mit"

# Purchasing (purchasing/) puts custom fields on ERPNext's Contact, Purchase Order and Buying Settings, and
# its list script must load after ERPNext's own, so ERPNext installs first. The shop (shop/) overrides Webshop's
# Payment Request class and search, and Frappe lets the app that comes last in the installed apps win, so
# Webshop and the Payments app it sits on install first too.
required_apps = ["erpnext", "payments", "webshop"]

# The company app sets its own values in its hooks.py, under these keys (see docs/company-hooks.md):
#   hub_erp_roles          the roles that may sign in to the Hub (front_door/setup.py)
#   hub_erp_client_id      the name of the Hub's OAuth Client (front_door/setup.py)
#   hub_erp_client_name    the OAuth Client's app name, the Hub's name (front_door/setup.py)
#   hub_erp_email_account  the name of the outgoing Email Account (front_door/email.py)
#   hub_erp_company        the setup wizard's answers: the Company and the site's region (site_setup/)
#   hub_erp_setup_steps    the company app's own setup steps, run after hub_erp's (site_setup/run.py)
#   hub_erp_module_access  the modules each role shows (module_access/); none: users' modules are left alone
#   hub_erp_first_name_usernames  True: a new user's username is their first name (usernames/)
#   hub_erp_external_apps  the apps the drawer opens in a frame inside ERPNext (external_apps/)
#   hub_erp_order_exclusions  the functions that leave parts out of the ordering job's drafts, called once per run (ordering/exclusions.py)
#   hub_erp_service_history  the functions that add events to a unit's Service History (service/history.py); hub_erp's own
#                         are named below

# The "Login with email link" email carries `/signin?key=...`, not Frappe's own `/api/method/...` address
# (front_door/sign_in_link.py, and the email template in templates/emails/). The redirect sends the visitor,
# key and all, to Frappe's `login_via_key`, so Frappe checks the key and does the redirect after sign-in.
# The old address works as before. A 302, so no browser keeps it. Frappe's `login_via_key` is overridden below,
# so a person whose role has a home page lands there after the link, as after a password.
# `contractor_offer_links(doc)` gives a Notification on a Contractor Offer the signed Accept and Decline links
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

# Every user gets a Person id (a UUID) that the Hub keys them by (front_door/person_id.py).
# With `hub_erp_first_name_usernames`, a new user's username is the first name (first name + last initial
# when taken), not Frappe's `alan_rice` (usernames/apply.py). It runs before Frappe's own `validate`,
# which only fills an empty username.
# With `hub_erp_module_access`, every user's blocked modules follow their roles (module_access/apply.py).
# It runs in `validate`, after Frappe has copied a Role Profile's roles into the user, and after a
# Module Profile's rows.
doc_events = {
	"User": {
		"before_validate": [
			"hub_erp.front_door.person_id.give_person_id",
			"hub_erp.usernames.apply.give_username",
		],
		"validate": "hub_erp.module_access.apply.set_blocked_modules",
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
	# A phone number typed without spaces finds the customer or contact (service/desk/search.py).
	"Customer": {"validate": "hub_erp.service.desk.search.fill_phone_digits"},
	"Contact": {"validate": "hub_erp.service.desk.search.fill_phone_digits"},
	"Sales Order": {
		"validate": [
			"hub_erp.retiring.sales_order.refuse_retiring_parts_beyond_stock",
			"hub_erp.service.warranty_gate.check_order",
		],
		"before_update_after_submit": "hub_erp.retiring.sales_order.refuse_added_retiring_parts_beyond_stock",
		"on_update": "hub_erp.service.billing.on_order_update",
		"on_cancel": ["hub_erp.service.billing.on_order_gone", "hub_erp.service.rma.events.forget"],
		"on_trash": ["hub_erp.service.billing.on_order_gone", "hub_erp.service.rma.events.forget"],
		"on_change": "hub_erp.shipping.orders.on_sales_order_change",
	},
	"Stock Reservation Entry": {"on_change": "hub_erp.shipping.orders.on_reservation_change"},
	"Stock Settings": {"on_update": "hub_erp.shipping.settings.on_stock_settings_update"},
	"Supplier Group": {"validate": "hub_erp.purchasing.order_cycle.validate_supplier_group"},
	"Buying Settings": {"validate": "hub_erp.purchasing.settings.validate_buying_settings"},
	"Supplier Quotation": {
		"before_validate": "hub_erp.supplier_pi.quotation.before_validate",
		"validate": "hub_erp.supplier_pi.quotation.validate",
	},
	"Delivery Note": {
		"validate": "hub_erp.service.billing.set_warranty_expense_account",
		"before_submit": "hub_erp.shipping.scan.check_scanned",
		# The RMA's hook is first: a replacement unit takes the old unit's coverage before the sale looks for one to make.
		"on_submit": [
			"hub_erp.service.rma.events.on_delivery_note_submit",
			"hub_erp.service.sales.on_delivery_note_submit",
			"hub_erp.service.billing.on_shipment_submit",
		],
		# Read before ERPNext's own on_cancel drops the serial and batch bundles of the lines.
		"before_cancel": "hub_erp.service.sales.before_cancel",
		"on_cancel": [
			"hub_erp.service.sales.on_cancel",
			"hub_erp.service.rma.events.forget",
			"hub_erp.service.billing.on_shipment_gone",
		],
		"on_trash": "hub_erp.service.rma.events.forget",
		"on_change": "hub_erp.shipping.orders.on_delivery_note_change",
		"after_delete": "hub_erp.shipping.orders.on_delivery_note_change",
	},
	"Sales Invoice": {
		"validate": [
			"hub_erp.service.rma.events.check_sales_invoice",
			"hub_erp.service.billing.set_warranty_expense_account",
		],
		"on_submit": [
			"hub_erp.service.sales.on_sales_invoice_submit",
			"hub_erp.service.rma.events.on_sales_invoice_submit",
			"hub_erp.service.billing.on_shipment_submit",
		],
		# Read before ERPNext's own on_cancel drops the serial and batch bundles of the lines.
		"before_cancel": "hub_erp.service.sales.before_cancel",
		"on_cancel": [
			"hub_erp.service.sales.on_cancel",
			"hub_erp.service.rma.events.forget",
			"hub_erp.service.billing.on_shipment_gone",
		],
		"on_trash": "hub_erp.service.rma.events.forget",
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
	"Stock Ledger Entry": {"on_submit": "hub_erp.service.stock.restamp_moved_serials"},
	"Issue": {
		"before_validate": "hub_erp.service.claims.fill_customer_from_unit",
		"validate": "hub_erp.service.claims.check_conversation_url",
	},
	"Warranty Claim": {
		"before_validate": "hub_erp.service.claims.fill_coverage",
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
		"after_insert": "hub_erp.service.agent_access.workflows.start_accepted",
	},
	# A new Warranty Approver Role gets its rights on the claim's override at once (service/override_rights.py).
	"Support Settings": {"on_update": "hub_erp.service.override_rights.on_support_settings_update"},
	# ERPNext's own visit closes a claim with no hooks; this resolves its Issue afterwards (service/claims.py).
	"Maintenance Visit": {"on_submit": "hub_erp.service.claims.on_maintenance_visit_submit"},
	"Installation Note": {
		"on_submit": "hub_erp.service.installation.on_installation_note_submit",
		"on_cancel": "hub_erp.service.installation.on_installation_note_cancel",
	},
	"Task": {
		"before_insert": "hub_erp.service.visits.claim_on_insert",
		"after_insert": "hub_erp.service.agent_access.workflows.start_accepted",
		"validate": [
			"hub_erp.service.visits.require_completion_status",
			"hub_erp.service.contractors.visit_skills.add_model_skills",
		],
		"on_update": [
			"hub_erp.service.visits.on_task_update",
			"hub_erp.service.contractors.offers.on_task_update",
		],
	},
	"Timesheet": {"before_validate": "hub_erp.service.visits.default_billable"},
	"*": {
		"validate": "hub_erp.service.agent_access.edit_guard.refuse_agent_edit",
		# After Frappe's own attach hook, and before the Version is written: the Exploded View puts back the Drawing (PDF)
		# it hid from that hook.
		"on_update": "hub_erp.hub_erp.doctype.exploded_view.exploded_view.show_drawing",
	},
}

# The desk's "Cancel All" dialog of a Delivery Note or Sales Invoice leaves out the Warranty Coverage it made: a
# coverage needs a void reason, and the document's own `on_cancel` above voids it with one.
auto_cancel_exempted_doctypes = ["Warranty Coverage"]

# Purchasing (purchasing/): the Supplier Quotation form gets an "Apply" button for a supplier's PI, the
# Purchase Order form gets a "Send to supplier" button, and the list and form show "Sent" for a draft that
# was sent. Frappe loads a DocType's list script from each app in install order, so this one runs after
# ERPNext's and wraps its indicator; the custom fields are made by `after_install` and `after_migrate` below.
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
	"Customer": ["public/js/customer.js"],
	"Delivery Note": [
		"public/js/form_section.js",
		"public/js/case_path.js",
		"public/js/delivery_note.js",
		"public/js/delivery_note_scan.js",
		"public/js/rma_buttons.js",
	],
	"Sales Order": ["public/js/form_section.js", "public/js/case_path.js", "public/js/sales_order.js"],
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
	"Supplier Quotation": [
		"public/js/supplier_quotation.js",
		"public/js/supplier_quotation_apply.js",
	],
}
doctype_list_js = {
	"Purchase Order": "public/js/purchase_order_list.js",
	"Sales Order": "public/js/sales_order_list.js",
	"Warranty Claim": "public/js/warranty_claim_list.js",
	"Task": "public/js/task_list.js",
}

# Site defaults every company wants (site_defaults/site_defaults.py): no update pop-up, and CRM's "About" hidden.
# The same two hooks make the supplier fields of an Item (item_suppliers/apply.py). Its `validate` hook above
# fills the Item's `supplier_part_numbers` from the Item Supplier rows.
# `bench migrate` (every update) also applies the module map to the users that exist, so a change to the
# company's `hub_erp_module_access` reaches them without anyone saving each user.
# Purchasing (purchasing/) puts custom fields on ERPNext's Supplier Group, Buying Settings, Contact and
# Purchase Order, made on every install and migrate, with defaults that never overwrite a value a user set.
# Spec attributes (spec_attributes/) put a table of descriptive attributes on Item and a table of the expected
# ones on Item Group; the Item `validate` hooks above fill the expected rows and check the values.
after_install = [
	"hub_erp.site_defaults.site_defaults.apply_site_defaults",
	"hub_erp.item_suppliers.apply.apply_item_suppliers",
	"hub_erp.barcodes.apply.apply_barcodes",
	"hub_erp.purchasing.apply.apply_purchasing",
	"hub_erp.spec_attributes.apply.apply_spec_attributes",
	"hub_erp.supplier_pi.apply.apply_supplier_pi",
	"hub_erp.service.agent_access.apply.apply_agent_access",
	"hub_erp.service.apply.apply_service",
	"hub_erp.service.desk.apply.apply_service_desk",
	"hub_erp.typed_attachments.apply.apply_typed_attachments",
	"hub_erp.shop.apply.apply_shop",
	"hub_erp.shipping.apply.apply_shipping",
	"hub_erp.navigation.apply.apply_navigation",
]
after_migrate = [
	"hub_erp.site_defaults.site_defaults.apply_site_defaults",
	"hub_erp.item_suppliers.apply.apply_item_suppliers",
	"hub_erp.barcodes.apply.apply_barcodes",
	"hub_erp.purchasing.apply.apply_purchasing",
	"hub_erp.spec_attributes.apply.apply_spec_attributes",
	"hub_erp.supplier_pi.apply.apply_supplier_pi",
	"hub_erp.service.agent_access.apply.apply_agent_access",
	"hub_erp.service.apply.apply_service",
	"hub_erp.service.desk.apply.apply_service_desk",
	"hub_erp.typed_attachments.apply.apply_typed_attachments",
	"hub_erp.shop.apply.apply_shop",
	"hub_erp.shipping.apply.apply_shipping",
	"hub_erp.navigation.apply.apply_navigation",
	"hub_erp.module_access.apply.apply_to_all_users",
]

# The supplier's PI (supplier_pi/) lives on ERPNext's Supplier Quotation: a quotation with a `purchase_order` is a
# supplier invoice, checked on every save against the price list and the PO. `before_validate` fills a line's
# Item from the supplier part number; `validate` runs after ERPNext's own and checks the lines. The custom
# fields are made by the `after_install` and `after_migrate` hooks above.

# Intake and order (service/claims.py): an Issue names the unit (`serial_no`) and has a "Warranty Claim" button; the
# Warranty Claim has a table of parts, the Issue it serves and what the unit's coverage says (`parts_covered`,
# `labor_covered`). The claim's `before_validate` hook fills the two checks when it is new or its unit changes;
# the Issue's Connections list its claims. The warranty gate (service/warranty_gate.py): the claim's and the Sales Order's
# `validate` hooks refuse a line free under the warranty that the coverage does not cover, unless the approver role of
# Support Settings ticked the claim's Coverage Override; its `on_update` hook says the override on the claim and its Issue.
# A Warranty Component lists the spare parts it covers (service/components.py). The forms show the coverage view (`doctype_js` above). The custom
# fields and the Warranty Claim Part DocType are made by the `after_install` and `after_migrate` hooks above; they
# also turn on ERPNext's SLA tracking the first time, and `patches.txt` turns it on once on a site that had the
# service side before. The Issue's Connections come from `override_doctype_dashboards` below.

# RMA (service/rma/): a return authorization with a line per unit and an RMA Type per line (Refund, Replace, Repair or
# Return). Its buttons make drafts of ERPNext's own documents (a sales return, a Stock Entry, a Sales Order, a Warranty
# Claim, a Purchase Receipt return) and write their names on the line; the `doc_events` above tell the line when a person
# submits or cancels them. "RMA" under Create on an Issue, a Delivery Note, a Sales Invoice and a Serial No opens one
# (`doctype_js` above). The custom fields (Warranty Claim `rma`, Shipment `rma`, Purchase Receipt `supplier_rma_no`, a
# Support Settings entry) and the three starting RMA Types are made by the `after_install` and `after_migrate` hooks.

# The AI agent (service/agent_access/) is its own user with the role `Hub Agent`, which may open drafts and never
# submit, cancel or delete. The `after_install` and `after_migrate` hooks above set up its role, rights, user and
# review Workflows. The `"*"` `validate` hook keeps it out of a record a person has taken over: Frappe reads a
# Workflow state's "Only Allow Edit For" only in the browser.

# The visit (service/visits.py) is ERPNext's Task: the Warranty Claim form has a "Book visit" button, a submitted Maintenance
# Schedule has one for each pending row, and a saved Task moves the claim (Work In Progress, Closed) or the schedule
# row it serves (`doc_events` above). The claim cannot be Cancelled while a Task of it is open, and a new Timesheet row on its
# Task is billable unless the claim's labor is covered. The Task custom fields and the Field Service Project setting are
# made by the `after_install` and `after_migrate` hooks above.

# Contractors (service/contractors/): a contractor is a Supplier in the contractor group of Support Settings, with the area it
# serves, its skills (Service Skill; a model it is certified for is one) and its labor pricing (`public/js/supplier.js` shows
# that section). A visit needs skills (its Required Skills); the Task `validate` hook above adds its model's skills. The
# Contractor Explorer page lists the contractors ranked for a visit, and "Book visit" on a visit (`public/js/task.js`) opens
# it in a dialog; the pick fills the visit's Contractor. The fields, the group and the two price Items are made by the
# `after_install` and `after_migrate` hooks above.
# A Contractor Assignment Rule ranks the contractors by fixed steps with settings (the Preferred Contractors of the
# visit's customer, else of its dealer, a Customer table; the area; the skills; the price), and can offer a visit by
# itself, one contractor at a time (service/contractors/offers.py): the Task `on_update` hook above starts it and
# makes a Contractor Offer, which staff answer with its buttons, or the contractor with the signed links
# (`/contractor-offer` in `website_redirects`) that the Notification "New contractor offer" emails once a company turns
# it on (the `jinja` method above); the hourly job below
# expires an offer past its reply time and moves the visit to the next contractor, or to the Needs a Person list. The
# visit's Connections list its offers (`override_doctype_dashboards` below).

# The Case path bar (service/case_path.py, `public/js/case_path.js`) shows on the Issue, Warranty Claim, Sales Order, Delivery Note and
# visit Task forms where the record stands in its case, Case, Claim, Order, Shipped and Visit, with a link to each record. Each of
# those forms has the button of the step that is next: "Book visit" and "Solved remotely" (service/solve_remotely.py, which closes the
# Issue with a Resolution Type) on an Issue, "Book visit" and "Make Sales Order" on a claim, and "Ship items" on a claim's order.

# Parts and billing (service/billing.py): the Warranty Claim form has the button "Make Sales Order" and Create > "Make Quotation",
# "Make Sales Invoice", "Receive removed parts", and "Scrap removed parts" and "Return removed parts to supplier" for a removed part
# in stock, and a totals line under its parts (`doctype_js` above). A saved Sales Order of a
# claim tells the claim and its part rows (`doc_events` above), and so does the Delivery Note (or stock-moving Sales Invoice) that
# ships the last of a part's line (and a claim of parts only closes when the last one goes out); a Delivery Note or Sales Invoice line that is free under the warranty
# posts its cost to the Company's Warranty Expense Account (`validate` above); a cancelled or deleted Stock Entry, or Purchase Receipt
# return, gives the part back. The custom fields are made by the `after_install` and `after_migrate` hooks above.

# A retiring part is an Item with Allow Purchase off (retiring/). The Item `validate` hook above warns when
# Purchase Orders for it are still open. The Sales Order `validate` hook refuses a line beyond the part's
# free stock, and its `before_update_after_submit` hook refuses what ERPNext's Update Items adds beyond it.
# The usage and ordering jobs below leave a retiring part, and one past its End of Life, alone.

# The ship queue (shipping/): each submitted Sales Order has a stage, worked out from ERPNext's own records and never set
# by hand: On hold, Back ordered, Ready (its stock is reserved), Picking (a draft Delivery Note), Shipped. The Sales Order,
# Delivery Note and Stock Reservation Entry `on_change` hooks above (and the Delivery Note's `after_delete`) work it out
# again, and the Stock Settings `on_update` hook does it for every open order when the rule for partly reserved orders
# changes. The Sales Order list script adds "Print pick sheets" (draft Delivery Notes of the reserved stock, printed in
# the Delivery Note's default print format) and "Reserve stock". The fields and the list layouts (the queue's tabs) are
# made by the `after_install` and `after_migrate` hooks above. A draft Delivery Note that "Print pick sheets" made
# has a scan check: the Delivery Note script (`public/js/delivery_note_scan.js`) scans each part's package, and the
# Delivery Note `before_submit` hook above refuses a submit until every stock line is scanned (shipping/scan.py).

# The usage job (usage/) writes each stock item's daily usage from the Stock Ledger once a day, and, in the
# reorder mode "From usage", its reorder level and quantity. Buying Settings has a "Recompute usage" button that runs the same function in the background.
#
# The ordering job (ordering/) makes the draft Purchase Orders of each Supplier Group whose next order date has
# come, from the Item Reorder rows (typed by hand, or kept by the usage job). The "Make drafts now" button on Supplier Group runs
# it for one group in the background.
#
# Global Search reads the DocTypes of Global Search Settings. These two join its default list, so a site that resets the
# list keeps them (service/desk/search.py adds them on a site that has it already).
global_search_doctypes = {"Default": [{"doctype": "RMA"}, {"doctype": "Warranty Claim"}]}

# The front door of the service side (service/desk/): the Workspace "Service Desk" with its Number Cards, quick lists and
# shortcuts, which is the home page of the role Support Team; the Role Profile "Service Agent" (the four ERPNext roles a
# case needs); a "Service" group in the Connections of Customer and Serial No; and the search flags and the `phone_digits`
# field that let Ctrl+K find a unit by its owner, a return by its customer, a claim by its unit, and a customer by a
# phone number typed without spaces. The `after_install` and `after_migrate` hooks above make them; the `doc_events`
# above fill `phone_digits`.
#
# The case screen: a Warranty Claim that becomes Closed resolves its Issue when it was the Issue's last open claim (the
# Warranty Claim `on_update` hook above, and `visits.update_claim` for a visit). The two list scripts in `doctype_list_js`
# show the real status of a claim and a Task, and "Proposed" only while a draft waits.
#
# The Customer 360 page (service/customer_360.py, page/customer_360/, frontend/src/pages/customer_360/): one search box, the customer's header,
# and the cards Right now, Machines (each with its next step, which opens a draft) and History. It reads `customer_summary.summary_of`
# with every open record and adds what it needs. A row in the Selling sidebar (navigation/placements.py), a shortcut on the Service Desk and View > Customer 360 on the
# Customer form (`doctype_js` above) open it; the patch `add_customer_360_shortcut` puts the shortcut on a Workspace made before it.
#
# Coverage (service/) is a Warranty Coverage per unit and source, in the module "Hub ERP". A Delivery Note or a
# Sales Invoice makes the standard coverage and the plan coverage; a sales return voids it; each stock movement
# of a serial and a daily job put the Serial No's warranty dates, maintenance status and customer back from it.
# The custom fields and the setting are made by `after_install` and `after_migrate` above (see docs/service/warranty-coverage.md).
scheduler_events = {
	"hourly": ["hub_erp.service.contractors.offers.expire_offers"],
	"daily": [
		"hub_erp.usage.job.recompute_usage",
		"hub_erp.ordering.job.make_due_drafts",
		"hub_erp.service.coverage.restamp_all",
		"hub_erp.shop.guest.cleanup.delete_stale_shoppers",
	],
}

# Guest checkout (shop/guest/): a guest who adds to the cart is signed in as a throwaway Website User, so Webshop's
# cart, order page and payment run unchanged. `place_order` above also puts the guest's email on the order, makes a
# User for it and mails the signed order link (`/guest-order` in `website_redirects`), which shows the order and its
# Pay step and signs no one in. A guest who signs in later with that email gets the guest orders linked to their
# account (`on_session_creation`); the daily job deletes shoppers that never ordered. The on/off box, the guest
# Customer Group and the link's days are fields on Webshop Settings, made by `after_install` and `after_migrate`
# above. The browser side is the last script of `web_include_js`.
on_session_creation = ["hub_erp.shop.guest.claim.claim_guest_orders"]

# Installed base (service/): an Installation Note records, on each unit's Serial No, where and when the unit was
# installed (`doc_events` above); a stock movement that takes the unit from that customer clears it again. The
# Script Reports "Installed Base" (a customer's units) and "Service History" (one unit's events) read them. The
# Service History asks every function under `hub_erp_service_history`: these are the events ERPNext and this app have today. A
# company app adds its own function to the list.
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

# The app drawer (the apps screen and the app switcher) shows ERPNext as "ERP" and CRM as "CRM", with the
# Hub's icons (app_drawer/). `boot_session` brands the boot's `app_data`; the override brands `get_apps`
# and adds the external apps the user may open.
# The second override refuses a private file in S3 to a user who may not read it (s3/private_files.py).
# hub_erp owns both methods: an app that loads later and overrides one replaces hub_erp's (see docs/app-drawer.md and docs/s3.md).
boot_session = "hub_erp.app_drawer.app_brands.extend_boot"
override_whitelisted_methods = {
	"frappe.apps.get_apps": "hub_erp.app_drawer.app_brands.get_branded_apps",
	"erpnext_s3_integration.api.get_file": "hub_erp.s3.private_files.get_file",
	"erpnext.accounts.doctype.payment_request.payment_request.make_payment_request": "hub_erp.shop.payment.make_payment_request",
	"webshop.webshop.shopping_cart.cart.place_order": "hub_erp.shop.guest.checkout.place_order",
	"webshop.webshop.api.get_product_filter_data": "hub_erp.shop.search.get_product_filter_data",
	"webshop.templates.pages.product_search.search": "hub_erp.shop.search.search",
	"frappe.www.login.login_via_key": "hub_erp.front_door.sign_in_link.login_via_key",
}

# The shop (shop/) is Webshop made ready to sell parts. The `after_install` and `after_migrate` hooks above apply its
# site defaults (shop/defaults.py) and its look, the Website Theme "Hub Shop" (shop/theme.py), and keep Webshop
# before hub_erp in the installed apps (shop/app_order.py). Its overrides: a customer's Pay button and Webshop's
# Payment Request class, which Frappe 16 refuses a customer (shop/payment.py), and exact-code-first search
# (shop/search.py). The script opens the product list in grid view. A part's stock in a group warehouse is read in one
# query (shop/group_stock.py, installed by `before_request` and `before_job` below). The product list counts its parts in
# the database and reads the party, stock and wishlist once for a page, not once for each part (shop/listing.py,
# installed the same way).
# The catalog rule (shop/catalog_rule.py) makes and publishes the Website Items that the rows of Shop Catalog
# Settings take (Item Groups and filters, `shop/catalog_filters.py`): the Item `on_update` and Item Price `on_update`
# and `after_delete` hooks above bring one Item to the rule, and the settings' "Publish now" button runs every Item
# in the background. The mark it keeps on a Website Item is a Custom Field made by `apply_shop`.
# The finished good filter (shop/finished_good_filter.py) is the tree of finished goods on the left of the product list.
# It is off until Shop Finished Good Filter Settings is enabled (see docs/shop.md, "Finished good filter"). Its script and
# styles load on every shop page and change nothing (search, paging, listing) on a site where it is off.
# The parts diagrams (exploded_view/shop.py) are an Exploded View with "Show in shop" of a finished good the filter lists: its
# page is `/parts-diagram/<finished_good>` (www/parts_diagram.py, `website_route_rules` below), reached from the drawing cards
# above the list (js/shop_drawing_cards.js) and the "See it on the drawing" links on a part's page.
override_doctype_class = {"Payment Request": "hub_erp.shop.payment.PaymentRequest"}
web_include_js = [
	"/shop_script_messages.js",
	"/assets/hub_erp/js/shop_grid_view.js",
	"/assets/hub_erp/js/guest_checkout.js",
	"/assets/hub_erp/js/shop_drawing_cards.js",
	"/assets/hub_erp/js/shop_finished_good_filter.js",
]
website_route_rules = [{"from_route": "/parts-diagram/<path:finished_good>", "to_route": "parts_diagram"}]
web_include_css = ["/assets/hub_erp/css/shop_finished_good_filter.css"]
# Frappe fills `__()`'s dictionary only on Desk. The first script is a page (www/shop_script_messages.js) that hands `__()` the
# translated strings, the Translation list included, of the scripts below it, in the visitor's language (shop/script_messages.py).

# The apps ERPNext opens in a frame (`hub_erp_external_apps`, such as Desk) get their own tiles in the same
# drawer, for the users with one of their roles (external_apps/). `extend_bootinfo` runs after Frappe reads
# the cached boot, so a change to the list reaches a signed-in user on the next load.
extend_bootinfo = ["hub_erp.external_apps.apps.extend_boot"]

# The Item Explorer (item_explorer/) lists parts with their stock, as a Desk page and a few whitelisted calls.
# The BOM form gets a "Compare with previous version" button that opens the Item Explorer page in compare mode
# (`doctype_js` above).

# The Exploded View (exploded_view/) is a drawing of a machine with hotspots at its callouts. `get_view` joins the
# hotspots to the lines of the machine's BOM by the BOM Item field named in Exploded View Settings. The Item form
# lists its drawings under "Connections" (`override_doctype_dashboards`). The viewer is the Desk page
# `exploded-view-viewer` (page/) and the bundle exploded_view.bundle.js; the Item form's "See it on the drawing" and the
# BOM form's "Open the drawing" (`doctype_js` above) open it.
# The Issue lists its Warranty Claims there too, and the Warranty Claim its visits (service/claims.py and
# service/visits.py). All go in this one dict: a second assignment would replace the first.
override_doctype_dashboards = {
	"Item": "hub_erp.exploded_view.dashboard.extend_item_dashboard",
	"Issue": ["hub_erp.service.claims.issue_dashboard"],
	"Warranty Claim": ["hub_erp.service.visits.claim_dashboard"],
	"Task": ["hub_erp.service.contractors.offers.task_dashboard"],
}

# Typed attachments (typed_attachments/): two Custom Fields on Frappe's File, `document_type` (a Link to the list
# `File Document Type`) and `file_language`, made by the `after_install` and `after_migrate` hooks above. The form
# sidebar's "Attach File" asks for them first (public/js/typed_attachments.js, in `app_include_js` below).

# Frappe's upload check for JavaScript in a PDF cannot read a PDF that has text in front of its header, as Dyaco's
# drawing PDFs do. The first mixin checks the bytes from the header on (exploded_view/pdf_file.py). The second keeps
# an S3 object another File still uses when a File is deleted, in every process (s3/shared_objects.py). The third
# deletes the copy Frappe wrote on the disk of a File the S3 app moved to S3 (s3/local_copies.py).
extend_doctype_class = {
	"File": [
		"hub_erp.exploded_view.pdf_file.PdfWithTextInFront",
		"hub_erp.s3.shared_objects.KeepsSharedObject",
		"hub_erp.s3.local_copies.DropsLocalCopy",
	]
}

# One module, "Hub ERP", holds every DocType, page and report of this app (modules.txt). It has no menu of its own: its
# screens sit in ERPNext's own sidebars, in the places ERPNext v16 keeps that kind of work (navigation/). Frappe's
# `code_only_modules` says "this module ships no navigation" and names the modules that carry it, so a Hub ERP screen opens
# inside Stock, Quality or Setup, and the module has no dock entry or sidebar. The names are Module Defs.
code_only_modules = {"Hub ERP": ["Stock", "Quality Management", "Setup"]}

# Desk scripts. The sign-out script loads each framed app's sign-out page in a hidden frame before ERPNext
# signs the user out (see docs/external-apps.md). The other hides Frappe's own links (About, Frappe
# Support, documentation); site setup hides the Help menu rows (help_menu/). See docs/frappe-links.md.
app_include_css = ["/assets/hub_erp/css/hub_page.css"]
app_include_js = [
	"/assets/hub_erp/js/sign_out_fan_out.js",
	"/assets/hub_erp/js/hide_frappe_links.js",
	"/assets/hub_erp/js/typed_attachments.js",
]

# Uploads to S3 go up with no ACL (s3/object_acl.py). It does nothing on a bench without the S3 app. Frappe
# serves hooks from its Redis cache, so a process may never import this file; these hooks run in every request
# and every background job. `bench execute` runs neither, so site setup calls `install()` itself.
# The same hooks run supplier_pi/no_price_insert.py, which stops ERPNext adding an Item Price while a PI is validated,
# and shop/group_stock.py, which reads a part's stock in a group warehouse in one query instead of one per warehouse,
# and shop/listing.py, which counts the shop's product list in the database and reads a page's parts at once,
# and shop/guest/visitor_party.py, which gives a visitor who is not signed in a Customer that is never saved.
before_request = [
	"hub_erp.s3.object_acl.install",
	"hub_erp.supplier_pi.no_price_insert.install",
	"hub_erp.shop.group_stock.install",
	"hub_erp.shop.listing.install",
	"hub_erp.shop.guest.visitor_party.install",
]
before_job = [
	"hub_erp.s3.object_acl.install",
	"hub_erp.supplier_pi.no_price_insert.install",
	"hub_erp.shop.group_stock.install",
	"hub_erp.shop.listing.install",
	"hub_erp.shop.guest.visitor_party.install",
]
