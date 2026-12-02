# License: MIT
"""Email-link sign-in: the ERP's one outgoing Email Account and the System Settings that turn the link on.

    bench --site erp execute hub_erp.front_door.email.apply_email

The company's site setup script runs it with the ERPNEXT_SMTP_* keys of secrets/<env>.env in the
environment, and `HUB_ERP_ENV`. The company app's `hooks.py` names the account (`hub_erp_email_account`).
Safe to run again. Password sign-in stays on here; `passwords.lock_passwords` turns it off.

The framework connects to the SMTP server and logs in when it saves the Email Account, so a wrong host,
port, user or password stops the run with the framework's own error before it saves anything.
"""

import os
import re
import sys
from collections.abc import Mapping

import frappe

from hub_erp.front_door.types.smtp_settings import SmtpSettings
from hub_erp.shared.company_hooks import hook_value
from hub_erp.shared.entry_point import entry_point
from hub_erp.shared.environment import DEV, deployment, read_setting
from hub_erp.shared.types.setup_error import SetupError

SMTPS_PORT = 465
# The link works for 10 minutes and once. The rate limit counts both asking for a link and using
# one, per hour per IP; the framework's default of 5 would stop an office that shares one address.
SIGN_IN_SETTINGS = {
	"login_with_email_link": 1,
	"login_with_email_link_expiry": 10,
	"rate_limit_email_link_login": 30,
}
_SENDER = re.compile(r"[^@\s]+@[^@\s][^@\s.]*\.[^@\s]+")


@entry_point
def apply_email(environ: Mapping[str, str] | None = None) -> None:
	settings = load_smtp_settings(os.environ if environ is None else environ)
	if settings:
		saved = _ensure_account(hook_value("hub_erp_email_account"), settings)
		_say(
			f"Outgoing email: {settings.sender} through {settings.host}:{settings.port}; {'saved' if saved else 'already set'}."
		)
	else:
		_say(
			"Outgoing email: ERPNEXT_SMTP_HOST is empty in secrets/dev.env, so no Email Account (dev sends no mail)."
		)
	changed = _ensure_sign_in_settings()
	_say(f"Email-link sign-in: on; saved {', '.join(changed) or 'nothing'}.")
	frappe.db.commit()


def load_smtp_settings(environ: Mapping[str, str]) -> SmtpSettings | None:
	"""The ERPNEXT_SMTP_* keys, checked. Dev may leave them all empty (None); prod must set every one."""
	if deployment(environ) == DEV and not environ.get("SMTP_HOST", "").strip():
		return None
	env = deployment(environ)
	host = read_setting(environ, "SMTP_HOST")
	port = read_setting(environ, "SMTP_PORT")
	if not port.isdigit() or not 0 < int(port) < 65536:
		raise SetupError(f"ERPNEXT_SMTP_PORT in secrets/{env}.env must be a port number, such as 587.")
	user = read_setting(environ, "SMTP_USER")
	password = read_setting(environ, "SMTP_PASSWORD")
	sender = read_setting(environ, "SMTP_SENDER")
	if not _SENDER.fullmatch(sender):
		raise SetupError(f"ERPNEXT_SMTP_SENDER in secrets/{env}.env must be an email address.")
	return SmtpSettings(host=host, port=int(port), user=user, password=password, sender=sender)


def wanted_account(name: str, settings: SmtpSettings) -> dict:
	"""The Email Account's values. Port 465 starts TLS at once (SSL); any other port upgrades with STARTTLS."""
	implicit_tls = settings.port == SMTPS_PORT
	return {
		"email_account_name": name,
		"email_id": settings.sender,
		"login_id_is_different": 1,
		"login_id": settings.user,
		"smtp_server": settings.host,
		"smtp_port": str(settings.port),
		"use_tls": int(not implicit_tls),
		"use_ssl_for_outgoing": int(implicit_tls),
		"enable_outgoing": 1,
		"default_outgoing": 1,
		"enable_incoming": 0,
		"awaiting_password": 0,
		# The mail comes from the sender whoever asks for the link.
		"always_use_account_email_id_as_sender": 1,
	}


def _ensure_account(name: str, settings: SmtpSettings) -> bool:
	values = wanted_account(name, settings)
	if not frappe.db.exists("Email Account", name):
		frappe.get_doc({"doctype": "Email Account", **values, "password": settings.password}).insert(
			ignore_permissions=True
		)
		return True
	account = frappe.get_doc("Email Account", name)
	current_password = account.get_password("password", raise_exception=False)
	if (
		all(account.get(field) == value for field, value in values.items())
		and current_password == settings.password
	):
		return False
	account.update({**values, "password": settings.password}).save(ignore_permissions=True)
	return True


def _ensure_sign_in_settings() -> list[str]:
	"""Returns the settings it saved. The document is not saved when it already has the values."""
	system_settings = frappe.get_single("System Settings")
	changed = [field for field, value in SIGN_IN_SETTINGS.items() if system_settings.get(field) != value]
	if changed:
		system_settings.update(SIGN_IN_SETTINGS)
		system_settings.save(ignore_permissions=True)
	return changed


def _say(line: str) -> None:
	print(line, file=sys.stderr)
