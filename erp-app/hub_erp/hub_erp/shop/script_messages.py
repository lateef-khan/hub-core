# License: MIT
"""The translations of hub_erp's web scripts, for a public page.

The framework fills `frappe._messages`, the dictionary `__()` reads, only on Desk. On a web page it stays empty, so the
Translation list (and the app's own translation files) reached the Python and Jinja strings of the shop but not
those of its scripts. The page `/shop_script_messages.js` (www/) is a script that the framework renders for each visitor, in
their language, the way it renders `/website_script.js`; `web_include_js` loads it first on every web page, so the
other scripts find `frappe._messages` filled.

The strings are read from the scripts in `web_include_js` with the framework's own extractor, so a new `__()` in one of them
is covered without a list to keep. Only a string that has a translation is sent: `__()` returns the English text for
the rest.
"""

import functools

import frappe
from frappe import _
from frappe.translate import get_messages_from_file

APP = "hub_erp"
ASSETS = f"/assets/{APP}/"


@functools.cache
def script_strings() -> tuple[tuple[str, str | None], ...]:
	"""The (string, context) pairs that the scripts of this app in `web_include_js` pass to `__()`."""
	found = {}
	for url in frappe.get_hooks("web_include_js", app_name=APP):
		if not url.startswith(ASSETS):
			continue
		path = frappe.get_app_path(APP, "public", url.removeprefix(ASSETS))
		for _file, message, context, _line in get_messages_from_file(path):
			found[(message, context)] = None
	return tuple(found)


def translated_script_strings() -> dict[str, str]:
	"""The strings of the scripts that have a translation in the visitor's language, keyed the way `__()` looks
	them up: the text, or "text:context"."""
	translated = {}
	for message, context in script_strings():
		text = _(message, context=context)
		if text != message:
			translated[f"{message}:{context}" if context else message] = text
	return translated
