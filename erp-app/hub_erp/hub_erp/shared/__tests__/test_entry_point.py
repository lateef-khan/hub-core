# License: MIT

from unittest import mock

import pytest

from hub_erp.shared import entry_point as module
from hub_erp.shared.types.setup_error import SetupError


@pytest.fixture
def frappe():
	with mock.patch.object(module, "frappe") as frappe:
		yield frappe


def test_the_function_runs_as_administrator_and_returns_its_value(frappe):
	@module.entry_point
	def work(value):
		return value + 1

	assert work(1) == 2
	frappe.set_user.assert_called_once_with("Administrator")


def test_a_setup_error_prints_its_message_undoes_the_changes_and_exits_with_status_1(frappe, capsys):
	@module.entry_point
	def work():
		raise SetupError("ERPNEXT_SMTP_HOST must be set in secrets/prod.env.")

	with pytest.raises(SystemExit) as exit_:
		work()
	assert exit_.value.code == 1
	assert "ERPNEXT_SMTP_HOST must be set in secrets/prod.env." in capsys.readouterr().err
	frappe.db.rollback.assert_called_once_with()


def test_any_other_error_prints_its_traceback_and_exits_with_status_1(frappe, capsys):
	@module.entry_point
	def work():
		raise ValueError("boom")

	with pytest.raises(SystemExit) as exit_:
		work()
	assert exit_.value.code == 1
	assert "ValueError: boom" in capsys.readouterr().err
	frappe.db.rollback.assert_called_once_with()
