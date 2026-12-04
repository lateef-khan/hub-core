# License: MIT
"""Sets a property of a field with a Property Setter, and the list of a Select field whose names the installed apps
list in their hooks.py.

A provider list (the Address services, the tax providers, the tracking providers) is the names an installed app lists,
so a DocType cannot hold it as fixed options. Each area writes its list here on every install and migrate, from its
hook. The form then shows the list as it shows any Select, and the framework refuses a saved value that is not in it.

A Property Setter is made only when its value differs, so a second run changes nothing.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def set_property(doctype: str, fieldname: str, prop: str, value: str, kind: str) -> None:
	now = frappe.db.get_value(
		"Property Setter", {"doc_type": doctype, "field_name": fieldname, "property": prop}, "value"
	)
	if now == value:
		return

	make_property_setter(doctype, fieldname, prop, value, kind)


def set_provider_list(doctype: str, fieldname: str, names: list[str], blank_first: bool = False) -> None:
	"""Makes `names` the options of the Select `fieldname` of `doctype`. `blank_first` puts an empty choice first, for
	a field that may be left empty."""
	options = ["", *names] if blank_first else names

	set_property(doctype, fieldname, "options", "\n".join(options), "Text")
