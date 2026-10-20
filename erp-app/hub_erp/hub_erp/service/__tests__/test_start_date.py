# License: MIT

from datetime import date
from unittest import mock

import pytest

from hub_erp.service import start_date as module

DEFAULT = date(2026, 10, 20)


@pytest.fixture
def hooks():
	with (
		mock.patch.object(module, "hook_functions") as hook_functions,
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
	):
		hook_functions.return_value = []
		yield hook_functions


def ask():
	return module.start_date_for(
		serial_no="SN-1",
		item_code="TREADMILL",
		kind=module.STANDARD,
		voucher_doctype="Sales Invoice",
		voucher_name="SINV-1",
		default=DEFAULT,
	)


def test_with_no_company_hook_the_default_is_the_start_date(hooks):
	assert ask() == DEFAULT


def test_the_last_installed_apps_answer_is_the_start_date(hooks):
	hooks.return_value = [mock.Mock(return_value="2026-01-01"), mock.Mock(return_value="2026-02-02")]
	assert ask() == date(2026, 2, 2)


def test_a_hook_that_has_no_answer_keeps_the_default(hooks):
	hooks.return_value = [mock.Mock(return_value=None)]
	assert ask() == DEFAULT


def test_the_hook_is_told_which_unit_and_document_it_is_asked_about(hooks):
	hook = mock.Mock(return_value=None)
	hooks.return_value = [hook]
	ask()
	hook.assert_called_once_with(
		serial_no="SN-1",
		item_code="TREADMILL",
		kind="standard",
		voucher_doctype="Sales Invoice",
		voucher_name="SINV-1",
		default=DEFAULT,
	)
