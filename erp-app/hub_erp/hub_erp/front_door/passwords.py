# License: MIT
"""Email link as the only way in: turns the ERP's password sign-in off, and back on.

    bench --site erp execute hub_erp.front_door.passwords.lock_passwords
    bench --site erp execute hub_erp.front_door.passwords.unlock_passwords

Locked, the login page hides the password form and the framework refuses every password sign-in, the
Administrator's too. API keys still work. Break-glass for Administrator is on the server:
`bench --site erp browse --user Administrator`. The framework refuses to lock when no other sign-in is on,
so run `email.apply_email` first.
"""

import sys

import frappe

from hub_erp.shared.entry_point import entry_point
from hub_erp.shared.types.setup_error import SetupError


@entry_point
def lock_passwords() -> None:
	_set_user_pass_login_disabled(1)


@entry_point
def unlock_passwords() -> None:
	_set_user_pass_login_disabled(0)


def _set_user_pass_login_disabled(disabled: int) -> None:
	system_settings = frappe.get_single("System Settings")
	if disabled and not system_settings.login_with_email_link:
		raise SetupError("Email-link sign-in is off, so the ERP would have no way in. Run apply_email first.")
	if system_settings.disable_user_pass_login != disabled:
		system_settings.disable_user_pass_login = disabled
		system_settings.save(ignore_permissions=True)
		frappe.db.commit()
	print(f"Password sign-in: {'off, email link only' if disabled else 'on'}.", file=sys.stderr)
