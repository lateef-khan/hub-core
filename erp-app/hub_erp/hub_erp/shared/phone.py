# License: MIT
"""One stored form for a phone number: `+<country code>-<national number>`, for example `+1-5125550142`.

It is the form the framework's own Phone field stores (`"<isd>-" + <number>`), so a later switch of a field to that type
needs no data change. It is not plain E.164 (`+15125550142`) on purpose: Global Search reads a number as the words
`+1` and `5125550142` (`-` and `+` split words), so a search for the number or for its start finds it. E.164 is one
`replace("-", "")` away.

The library is `phonenumbers`, a dependency of the framework itself. The framework uses it only to check a number, never to
rewrite one.
"""

import frappe
import phonenumbers


def normalize(text: str | None, region: str | None) -> str | None:
	"""The stored form of `text`, typed any way a person types a number (`(512) 555-0142`, `+1 512 555 0142`,
	`011 44 20 7946 0958`). A number typed without its country code is read as one of `region`. An extension is
	kept after a comma (`+1-5125550142,204`).

	None when `text` is not a valid number: too short, a wrong area code, or no country code with no `region`.
	"""
	try:
		number = phonenumbers.parse(text or "", region)
	except phonenumbers.NumberParseException:
		return None
	if not phonenumbers.is_valid_number(number):
		return None

	stored = f"+{number.country_code}-{phonenumbers.national_significant_number(number)}"
	return f"{stored},{number.extension}" if number.extension else stored


def home_region() -> str | None:
	"""The ISO code of the country in System Settings (`US`), which a number typed without a country code is
	read in. None when the site has no country, or one with no code."""
	country = frappe.get_system_settings("country")

	code = country and frappe.get_cached_value("Country", country, "code")
	return code.upper() if code else None
