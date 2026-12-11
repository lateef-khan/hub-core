# License: MIT
"""Lets the tests run with pytest alone, with no bench and no site.

The framework is not installed where the tests run. When it is not importable, put a mock in its place
for every module the app imports. The tests then patch what they need on the module under test.
"""

import importlib.util
import sys
from unittest.mock import MagicMock

import pytest

FRAPPE_MODULES = (
	"erpnext",
	"erpnext.buying",
	"erpnext.buying.doctype",
	"erpnext.buying.doctype.purchase_order",
	"erpnext.buying.doctype.purchase_order.purchase_order",
	"erpnext.controllers",
	"erpnext.controllers.accounts_controller",
	"erpnext.controllers.sales_and_purchase_return",
	"erpnext.controllers.website_list_for_contact",
	"erpnext.accounts",
	"erpnext.accounts.doctype",
	"erpnext.accounts.doctype.payment_request",
	"erpnext.accounts.doctype.payment_request.payment_request",
	"erpnext.setup",
	"erpnext.setup.doctype",
	"erpnext.setup.doctype.brand",
	"erpnext.setup.doctype.brand.brand",
	"erpnext.setup.doctype.item_group",
	"erpnext.setup.doctype.item_group.item_group",
	"erpnext.stock",
	"erpnext.support",
	"erpnext.support.doctype",
	"erpnext.support.doctype.issue_type",
	"erpnext.support.doctype.issue_type.issue_type",
	"erpnext.stock.doctype.item",
	"erpnext.stock.doctype.item.item",
	"erpnext.stock.doctype.serial_no",
	"erpnext.stock.doctype.serial_no.serial_no",
	"erpnext.stock.get_item_details",
	"erpnext.stock.reorder_item",
	"erpnext.stock.serial_batch_bundle",
	"erpnext.stock.utils",
	"erpnext.stock.doctype",
	"erpnext.stock.doctype.material_request",
	"erpnext.stock.doctype.material_request.material_request",
	"frappe",
	"frappe.apps",
	"frappe.automation",
	"frappe.automation.doctype",
	"frappe.automation.doctype.assignment_rule",
	"frappe.automation.doctype.assignment_rule.assignment_rule",
	"frappe.cache_manager",
	"frappe.contacts",
	"frappe.contacts.doctype",
	"frappe.contacts.doctype.address",
	"frappe.contacts.doctype.address.address",
	"frappe.contacts.doctype.contact",
	"frappe.contacts.doctype.contact.contact",
	"frappe.core",
	"frappe.core.doctype",
	"frappe.core.doctype.communication",
	"frappe.core.doctype.communication.email",
	"frappe.custom",
	"frappe.custom.doctype",
	"frappe.custom.doctype.custom_field",
	"frappe.custom.doctype.custom_field.custom_field",
	"frappe.custom.doctype.property_setter",
	"frappe.custom.doctype.property_setter.property_setter",
	"frappe.email",
	"frappe.email.doctype",
	"frappe.email.doctype.email_template",
	"frappe.email.doctype.email_template.email_template",
	"frappe.installer",
	"frappe.model",
	"frappe.monitor",
	"frappe.model.naming",
	"frappe.model.rename_doc",
	"frappe.model.workflow",
	"frappe.permissions",
	"frappe.rate_limiter",
	"frappe.translate",
	"frappe.query_builder",
	"frappe.search",
	"frappe.search.sqlite_search",
	"frappe.query_builder.functions",
	"frappe.sessions",
	"frappe.utils",
	"frappe.utils.background_jobs",
	"frappe.utils.file_manager",
	"frappe.utils.modules",
	"frappe.utils.nestedset",
	"frappe.utils.pdf",
	"frappe.utils.password",
	"frappe.utils.synchronization",
	"frappe.utils.user",
	"frappe.utils.verified_command",
	"frappe.website",
	"frappe.website.page_renderers",
	"frappe.website.page_renderers.base_renderer",
	"frappe.website.page_renderers.template_page",
	"frappe.website.utils",
	"frappe.www",
	"frappe.www.login",
	"frappe.desk",
	"frappe.desk.reportview",
	"frappe.desk.search",
	"frappe.desk.doctype",
	"frappe.desk.doctype.global_search_settings",
	"frappe.desk.doctype.global_search_settings.global_search_settings",
	"frappe.desk.doctype.notification_log",
	"frappe.desk.doctype.notification_log.notification_log",
	"frappe.desk.page",
	"frappe.desk.page.setup_wizard",
	"frappe.desk.page.setup_wizard.setup_wizard",
	"payments",
	"payments.payment_gateways",
	"payments.payment_gateways.doctype",
	"payments.payment_gateways.doctype.paypal_settings",
	"payments.payment_gateways.doctype.paypal_settings.paypal_settings",
	"pypika",
	"rq",
	"rq.exceptions",
	"webshop",
	"webshop.templates",
	"webshop.templates.pages",
	"webshop.templates.pages.product_search",
	"webshop.webshop",
	"webshop.webshop.api",
	"webshop.webshop.doctype",
	"webshop.webshop.doctype.website_item",
	"webshop.webshop.doctype.website_item.website_item",
	"webshop.webshop.redisearch_utils",
	"webshop.webshop.doctype.override_doctype",
	"webshop.webshop.doctype.override_doctype.payment_request",
	"webshop.webshop.product_data_engine",
	"webshop.webshop.product_data_engine.query",
	"webshop.webshop.shopping_cart",
	"webshop.webshop.shopping_cart.cart",
	"webshop.webshop.shopping_cart.product_info",
)


def _frappe_is_installed() -> bool:
	try:
		return importlib.util.find_spec("frappe") is not None
	except ImportError:
		return False


if not _frappe_is_installed():
	for _name in FRAPPE_MODULES:
		sys.modules[_name] = MagicMock(name=_name)
	# `@frappe.whitelist(...)` must hand back the function, not a mock, so a test can call it.
	sys.modules["frappe"].whitelist = lambda *_args, **_kwargs: lambda fn: fn
	sys.modules["frappe"].validate_and_sanitize_search_inputs = lambda fn: fn
	# `_("text")` gives the text back, so a test can read a message.
	sys.modules["frappe"]._ = lambda text, *_args, **_kwargs: text
	# `flt(value)` reads a blank or missing number as 0.0, as the framework's does.
	sys.modules["frappe.utils"].flt = lambda value, *_args, **_kwargs: float(value or 0)
	# `@rate_limit(...)` likewise hands back the function.
	sys.modules["frappe.rate_limiter"].rate_limit = lambda *_args, **_kwargs: lambda fn: fn
	# hub_erp's page renderer for the contractor money pages extends the framework's, so the stand-ins must be classes. `TemplatePage`
	# keeps what it is made with, so a test reads which page the renderer made and what it set on it.
	sys.modules["frappe.website.page_renderers.base_renderer"].BaseRenderer = type(
		"BaseRenderer",
		(),
		{
			"__init__": lambda self, path=None, http_status_code=None: self.__dict__.update(
				path=path.strip("/ "), http_status_code=http_status_code or 200
			)
		},
	)
	sys.modules["frappe.website.page_renderers.template_page"].TemplatePage = type(
		"TemplatePage",
		(),
		{
			"__init__": lambda self, path, http_status_code=None: self.__dict__.update(
				path=path, http_status_code=http_status_code
			),
			"render": lambda self: f"rendered {self.path} as {self.http_status_code}",
		},
	)
	# hub_erp's PayPal Settings class extends the payments app's, so the stand-in must be a class.
	sys.modules["payments.payment_gateways.doctype.paypal_settings.paypal_settings"].PayPalSettings = type(
		"PayPalSettings", (), {}
	)
	# hub_erp's Issue Type class extends the ERP's and the framework's nested set, so the stand-ins must be classes.
	sys.modules["erpnext.support.doctype.issue_type.issue_type"].IssueType = type("IssueType", (), {})
	sys.modules["frappe.utils.nestedset"].NestedSet = type("NestedSet", (), {})
	# hub_erp's Payment Request class extends Webshop's, so the stand-in must be a class.
	sys.modules["webshop.webshop.doctype.override_doctype.payment_request"].PaymentRequest = type(
		"PaymentRequest", (), {"set_as_paid": lambda self: "paid"}
	)


@pytest.fixture(autouse=True)
def _a_request_of_its_own():
	"""Each test is a request of its own, as each call is on a site: the search rules and the role choices one request
	gathers (`hub_erp.search.rules`, `hub_erp.access.choices`) are not seen by the next."""
	import frappe

	from hub_erp.access import choices
	from hub_erp.search import rules

	setattr(frappe.local, rules.REQUEST_KEY, None)
	setattr(frappe.local, choices.REQUEST_KEY, None)
