# License: MIT
"""Hides the framework and the ERP links from the Desk's Help menu.

The framework and the ERP fill Navbar Settings' help items with About, Frappe Support, Documentation, User
Forum, Frappe School and Report an Issue. The company's users should not see links to the framework's documents,
forum, support or code, so setup marks those rows hidden. Other rows stay, System Health among them.
A hidden row stays in the table, and the menu skips it. When every row is hidden, the menu drops the
Help row.

The same rows come back after an upgrade adds a new one, so this runs on every setup, not once.
"""

from urllib.parse import urlparse

import frappe

# A link to one of these hosts is the framework's or the ERP's.
FRAPPE_HOSTS = ("frappe.io", "erpnext.com")
FRAPPE_GITHUB_HOST = "github.com"
FRAPPE_GITHUB_PATH = "/frappe/"
# The About row is an Action, not a link: it opens the framework's About dialog, with its GitHub links.
ABOUT_ACTION = "frappe.ui.toolbar.show_about"


def is_frappe_help_item(item) -> bool:
	"""True for a help item that opens the framework's About dialog or a web page of the framework or the ERP."""
	if item.item_type == "Action":
		return ABOUT_ACTION in (item.action or "")
	parsed = urlparse(item.route or "")
	host = (parsed.hostname or "").lower()
	if any(host == name or host.endswith(f".{name}") for name in FRAPPE_HOSTS):
		return True
	return host == FRAPPE_GITHUB_HOST and parsed.path.lower().startswith(FRAPPE_GITHUB_PATH)


def hide_frappe_help_items() -> list[str]:
	"""Returns the labels it hid. A row hidden already stays as it is, and a run that hides none saves nothing."""
	navbar_settings = frappe.get_single("Navbar Settings")
	to_hide = [
		item for item in navbar_settings.help_dropdown if not item.hidden and is_frappe_help_item(item)
	]
	if not to_hide:
		return []
	for item in to_hide:
		item.hidden = 1
	navbar_settings.save()
	return [item.item_label for item in to_hide]
