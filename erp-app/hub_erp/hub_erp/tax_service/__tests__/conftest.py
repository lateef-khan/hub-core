# License: MIT

from contextlib import ExitStack
from unittest import mock

import pytest

from hub_erp.tax_service import (
	estimate,
	payment_gate,
	registry,
	reporting,
	request_builder,
	settings,
	tax_codes,
	tax_rows,
)
from hub_erp.tax_service.__tests__.support import ADDRESS, Site, provider_class, throw


@pytest.fixture
def site():
	provider = provider_class(tax=107.5)
	fake = Site(provider)
	frappe = mock.MagicMock()
	settings_doc = mock.MagicMock()
	settings_doc.get.side_effect = lambda field, default=None: fake.saved.get(field, default)
	settings_doc.get_password.return_value = "key"
	frappe.get_cached_doc.return_value = settings_doc
	frappe.get_hooks.return_value = {"Fake": ["fake.Provider"]}
	frappe.get_attr.side_effect = lambda path: fake.provider
	frappe.db.get_value.side_effect = lambda doctype, name, field=None, *a, **kw: {
		("Address", "ADDR"): ADDRESS,
		("Country", "United States"): "us",
	}.get((doctype, name))
	frappe.get_all.return_value = []
	frappe.throw.side_effect = throw
	frappe.msgprint.side_effect = lambda message, **kw: fake.messages.append(message)
	with ExitStack() as stack:
		for target in (
			estimate,
			payment_gate,
			reporting,
			settings,
			registry,
			request_builder,
			tax_codes,
			tax_rows,
		):
			stack.enter_context(mock.patch.object(target, "frappe", frappe))
		stack.enter_context(mock.patch.object(request_builder, "get_company_address"))
		fake.frappe = frappe
		yield fake
