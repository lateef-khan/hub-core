# License: MIT

import re
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import recipients as module


def frappe_split_emails(text):
	"""Frappe v16's `split_emails`: a tab or new line becomes a space, then it splits on commas outside quotes."""
	flat = re.sub(r"[\t\n\r]", " ", text or "")
	return [part.strip() for part in re.split(r'[,\n](?=(?:[^"]|"[^"]*")*$)', flat) if part.strip()]


@pytest.fixture
def checked():
	"""The addresses the Supplier's save hands to Frappe's email validation."""
	with (
		mock.patch.object(module, "split_emails", side_effect=frappe_split_emails),
		mock.patch.object(module, "validate_email_address") as validate,
	):
		yield validate


def test_addresses_on_separate_lines_are_checked_one_by_one(checked):
	supplier = SimpleNamespace(
		get={"po_email_to": "a@x.com\r\nb@y.com\n", "po_email_cc": "c@z.com, d@z.com"}.get
	)
	module.validate_po_recipients(supplier)
	assert [call.args[0] for call in checked.call_args_list] == ["a@x.com", "b@y.com", "c@z.com", "d@z.com"]


def test_empty_lists_check_nothing(checked):
	module.validate_po_recipients(SimpleNamespace(get={}.get))
	checked.assert_not_called()
