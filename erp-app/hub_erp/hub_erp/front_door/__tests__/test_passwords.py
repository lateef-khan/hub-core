# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.front_door import passwords


@pytest.fixture
def settings():
	with mock.patch.object(passwords, "frappe") as frappe:
		current = SimpleNamespace(login_with_email_link=1, disable_user_pass_login=0, save=mock.Mock())
		frappe.get_single.return_value = current
		current.frappe = frappe
		yield current


def test_lock_turns_password_sign_in_off_and_saves(settings):
	passwords.lock_passwords()

	assert settings.disable_user_pass_login == 1
	settings.save.assert_called_once()
	settings.frappe.db.commit.assert_called_once_with()


def test_unlock_turns_password_sign_in_back_on(settings):
	settings.disable_user_pass_login = 1

	passwords.unlock_passwords()

	assert settings.disable_user_pass_login == 0
	settings.save.assert_called_once()


def test_lock_when_already_locked_saves_nothing(settings):
	settings.disable_user_pass_login = 1

	passwords.lock_passwords()

	settings.save.assert_not_called()


def test_unlock_when_already_unlocked_saves_nothing(settings):
	passwords.unlock_passwords()

	settings.save.assert_not_called()


def test_lock_is_refused_while_email_link_sign_in_is_off(settings, capsys):
	settings.login_with_email_link = 0

	with pytest.raises(SystemExit) as exit_:
		passwords.lock_passwords()

	assert exit_.value.code == 1
	assert "Run apply_email first" in capsys.readouterr().err
	assert settings.disable_user_pass_login == 0
	settings.save.assert_not_called()


def test_unlock_is_allowed_while_email_link_sign_in_is_off(settings):
	settings.login_with_email_link = 0
	settings.disable_user_pass_login = 1

	passwords.unlock_passwords()

	assert settings.disable_user_pass_login == 0
