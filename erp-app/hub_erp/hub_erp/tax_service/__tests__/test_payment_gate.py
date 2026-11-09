# License: MIT
"""A Payment Request for a Sales Order or Sales Invoice the tax service could not price (Tax not checked) is
refused, so a customer cannot pay by link an amount with no tax. The seam is the `validate` hook of Payment Request."""

import pytest

from hub_erp.tax_service import payment_gate as module
from hub_erp.tax_service.__tests__.support import Doc, Thrown


def request(reference_doctype="Sales Order"):
	return Doc("Payment Request", reference_doctype=reference_doctype, reference_name="SAL-ORD-1")


def mark(site, value):
	site.frappe.db.get_value.side_effect = lambda doctype, name, field=None, *a, **kw: (
		value if (doctype, name, field) == ("Sales Order", "SAL-ORD-1", "tax_not_checked") else None
	)


@pytest.mark.parametrize("doctype", ["Sales Order", "Sales Invoice"])
def test_a_payment_request_for_a_document_with_the_tax_not_checked_is_refused(site, doctype):
	site.frappe.db.get_value.side_effect = lambda *a, **kw: 1

	with pytest.raises(Thrown, match="not checked"):
		module.check_payment_request(request(doctype))


def test_a_payment_request_for_a_document_with_its_tax_checked_is_allowed(site):
	mark(site, 0)

	module.check_payment_request(request())


def test_a_payment_request_for_another_document_is_not_refused(site):
	site.frappe.db.get_value.side_effect = lambda *a, **kw: 1

	module.check_payment_request(request("Purchase Order"))


def test_with_the_service_turned_off_a_leftover_mark_does_not_block_the_payment(site):
	site.saved["enabled"] = 0
	mark(site, 1)

	module.check_payment_request(request())
