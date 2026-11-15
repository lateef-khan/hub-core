# License: MIT

from unittest import mock

import pytest

from hub_erp.front_door import email
from hub_erp.front_door.types.smtp_settings import SmtpSettings
from hub_erp.shared.types.setup_error import SetupError

PROD = {
	"HUB_ERP_ENV": "prod",
	"SMTP_HOST": "smtp.resend.com",
	"SMTP_PORT": "587",
	"SMTP_USER": "resend",
	"SMTP_PASSWORD": "re_key",
	"SMTP_SENDER": "erp@example.com",
}
SETTINGS = SmtpSettings("smtp.resend.com", 587, "resend", "re_key", "erp@example.com")
ACCOUNT = "Acme Outgoing"


class FakeDoc:
	def __init__(self, values, password=None):
		self.values = dict(values)
		self.password = password
		self.save = mock.Mock()

	def get(self, field, default=None):
		return self.values.get(field, default)

	def get_password(self, field, raise_exception=True):
		return self.password

	def update(self, values):
		self.values.update(values)
		return self


@pytest.fixture
def site():
	with (
		mock.patch.object(email, "frappe") as frappe,
		mock.patch.object(email, "hook_value", return_value=ACCOUNT) as hook_value,
	):
		frappe.hook_value = hook_value
		yield frappe


def test_prod_reads_the_five_keys_as_they_are():
	assert email.load_smtp_settings(PROD) == SETTINGS


@pytest.mark.parametrize("name", ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_SENDER"])
def test_prod_without_a_key_stops_and_names_it(name):
	environ = {key: value for key, value in PROD.items() if key != name}
	with pytest.raises(SetupError, match=f"ERPNEXT_{name} must be set in secrets/prod.env"):
		email.load_smtp_settings(environ)


def test_dev_with_no_host_sends_no_mail():
	assert email.load_smtp_settings({"HUB_ERP_ENV": "dev"}) is None


def test_dev_with_a_host_needs_the_other_four_keys():
	with pytest.raises(SetupError, match="ERPNEXT_SMTP_PORT must be set in secrets/dev.env"):
		email.load_smtp_settings({"HUB_ERP_ENV": "dev", "SMTP_HOST": "localhost"})


@pytest.mark.parametrize("port", ["smtp", "0", "65536", "-1"])
def test_a_port_that_is_not_a_port_number_is_refused(port):
	with pytest.raises(SetupError, match="ERPNEXT_SMTP_PORT"):
		email.load_smtp_settings({**PROD, "SMTP_PORT": port})


@pytest.mark.parametrize(
	"sender", ["erp", "erp@", "Acme <erp@example.com>", "erp@example", "erp@example.", "erp@.com"]
)
def test_a_sender_that_is_not_an_email_address_is_refused(sender):
	with pytest.raises(SetupError, match="ERPNEXT_SMTP_SENDER"):
		email.load_smtp_settings({**PROD, "SMTP_SENDER": sender})


@pytest.mark.parametrize("sender", ["erp@mail.example.com", "erp@.mail.example"])
def test_a_sender_whose_domain_has_a_dot_inside_it_is_taken(sender):
	assert email.load_smtp_settings({**PROD, "SMTP_SENDER": sender}).sender == sender


def test_the_account_sends_as_the_sender_and_logs_in_as_the_smtp_user():
	account = email.wanted_account(ACCOUNT, SETTINGS)
	assert account["email_id"] == "erp@example.com"
	assert (account["login_id_is_different"], account["login_id"]) == (1, "resend")
	assert (account["enable_outgoing"], account["default_outgoing"], account["enable_incoming"]) == (1, 1, 0)


def test_port_587_upgrades_with_starttls_and_port_465_starts_tls_at_once():
	starttls = email.wanted_account(ACCOUNT, SETTINGS)
	assert (starttls["use_tls"], starttls["use_ssl_for_outgoing"]) == (1, 0)
	smtps = email.wanted_account(
		ACCOUNT, SmtpSettings("smtp.resend.com", 465, "resend", "re_key", "erp@example.com")
	)
	assert (smtps["use_tls"], smtps["use_ssl_for_outgoing"]) == (0, 1)


def test_a_missing_account_is_made_with_the_password(site):
	site.db.exists.return_value = False

	assert email._ensure_account(ACCOUNT, SETTINGS) is True
	spec = site.get_doc.call_args.args[0]
	assert (spec["doctype"], spec["password"], spec["smtp_server"]) == (
		"Email Account",
		"re_key",
		"smtp.resend.com",
	)


def test_the_account_is_named_by_the_hub_erp_email_account_hook(site):
	site.db.exists.return_value = False
	site.get_single.return_value = FakeDoc(email.SIGN_IN_SETTINGS)

	email.apply_email(PROD)

	site.hook_value.assert_called_once_with("hub_erp_email_account")
	spec = site.get_doc.call_args.args[0]
	assert spec["email_account_name"] == ACCOUNT
	site.db.exists.assert_called_once_with("Email Account", ACCOUNT)


def test_an_account_that_has_every_value_is_not_saved(site):
	account = FakeDoc(email.wanted_account(ACCOUNT, SETTINGS), password="re_key")
	site.db.exists.return_value = True
	site.get_doc.return_value = account

	assert email._ensure_account(ACCOUNT, SETTINGS) is False
	account.save.assert_not_called()


@pytest.mark.parametrize("changed", [{"smtp_server": "smtp.other.com"}, {"default_outgoing": 0}])
def test_an_account_that_differs_is_saved(site, changed):
	account = FakeDoc({**email.wanted_account(ACCOUNT, SETTINGS), **changed}, password="re_key")
	site.db.exists.return_value = True
	site.get_doc.return_value = account

	assert email._ensure_account(ACCOUNT, SETTINGS) is True
	assert account.values["smtp_server"] == "smtp.resend.com"
	account.save.assert_called_once()


def test_an_account_with_another_password_is_saved(site):
	account = FakeDoc(email.wanted_account(ACCOUNT, SETTINGS), password="old")
	site.db.exists.return_value = True
	site.get_doc.return_value = account

	assert email._ensure_account(ACCOUNT, SETTINGS) is True


def test_email_link_settings_are_on_with_a_10_minute_link_and_30_asks_an_hour(site):
	settings = FakeDoc({"login_with_email_link": 0, "login_with_email_link_expiry": 10})
	site.get_single.return_value = settings

	assert email._ensure_sign_in_settings() == ["login_with_email_link", "rate_limit_email_link_login"]
	assert (
		settings.values["login_with_email_link"],
		settings.values["login_with_email_link_expiry"],
		settings.values["rate_limit_email_link_login"],
	) == (1, 10, 30)
	settings.save.assert_called_once()


def test_settings_that_hold_the_values_are_not_saved(site):
	settings = FakeDoc(email.SIGN_IN_SETTINGS)
	site.get_single.return_value = settings

	assert email._ensure_sign_in_settings() == []
	settings.save.assert_not_called()


def test_password_sign_in_is_not_touched(site):
	settings = FakeDoc({**email.SIGN_IN_SETTINGS, "disable_user_pass_login": 0})
	site.get_single.return_value = settings
	site.db.exists.return_value = False

	email.apply_email(PROD)

	assert settings.values["disable_user_pass_login"] == 0


def test_dev_with_no_host_still_turns_the_email_link_on_and_makes_no_account(site):
	settings = FakeDoc({"login_with_email_link": 0})
	site.get_single.return_value = settings

	email.apply_email({"HUB_ERP_ENV": "dev"})

	assert settings.values["login_with_email_link"] == 1
	site.get_doc.assert_not_called()
	site.db.commit.assert_called_once_with()


def test_a_missing_prod_key_stops_before_anything_is_saved(site, capsys):
	with pytest.raises(SystemExit) as exit_:
		email.apply_email({"HUB_ERP_ENV": "prod"})

	assert exit_.value.code == 1
	assert "ERPNEXT_SMTP_HOST must be set in secrets/prod.env" in capsys.readouterr().err
	site.get_single.assert_not_called()
	site.db.commit.assert_not_called()
