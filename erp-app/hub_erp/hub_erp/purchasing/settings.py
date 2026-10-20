# License: MIT
"""The purchasing section of Buying Settings: its checks, and its defaults.

Buying Settings is ERPNext's own settings page. This app adds a section to it (`custom_fields.py`) for the
purchasing jobs that follow. Each setting is the user's to change at any time. The defaults go in only
where the user has not decided yet: a field with no stored value, an empty table.
"""

import frappe
from frappe import _

BUYING_SETTINGS = "Buying Settings"

DEFAULT_USAGE_MONTHS = 6
DEFAULT_COVER_MONTHS = 6
DEFAULT_PI_PRICE_TOLERANCE = 5
# The two ways the Item Reorder level and quantity are set. The value is what Buying Settings stores.
REORDER_MODE_ERPNEXT = "ERPNext default"
REORDER_MODE_USAGE = "Monthly usage"
DEFAULT_REORDER_MODE = REORDER_MODE_USAGE
DEFAULT_USAGE_STOCK_ENTRY_TYPE = "Material Issue"

USAGE_STOCK_ENTRY_TYPES = "usage_stock_entry_types"
USAGE_STOCK_ENTRY_TYPE_ROW = "Usage Stock Entry Type"

# A value with no row in `tabSingles` is one nobody has saved yet. A saved 0 is a row, so it stays.
SCALAR_DEFAULTS = {
	"usage_months": DEFAULT_USAGE_MONTHS,
	"reorder_mode": DEFAULT_REORDER_MODE,
	"cover_months": DEFAULT_COVER_MONTHS,
	"add_lead_time_demand": 0,
	"pi_price_tolerance": DEFAULT_PI_PRICE_TOLERANCE,
}


def validate_buying_settings(settings, method=None) -> None:
	"""The `validate` hook of Buying Settings: the months are above 0, the tolerance is not below 0, and a switch
	to the Monthly usage reorder mode says what the usage job then does to the Item Reorder rows.
	A site whose Buying Settings does not have the purchasing fields yet is not checked."""
	if not settings.meta.has_field("usage_months"):
		return
	for fieldname, label in (
		("usage_months", _("Usage window (months)")),
		("cover_months", _("Cover months")),
	):
		if (settings.get(fieldname) or 0) <= 0:
			frappe.throw(_("{0} must be more than 0.").format(label))
	tolerance = settings.get("pi_price_tolerance")
	if tolerance is not None and tolerance < 0:
		frappe.throw(_("PI price tolerance cannot be less than 0."))
	if settings.get("reorder_mode") == REORDER_MODE_USAGE and settings.has_value_changed("reorder_mode"):
		frappe.msgprint(
			_(
				"Reorder Mode is Monthly usage. From the next run the usage job writes the first Purchase row of each "
				"stock Item in the stock warehouse, and removes the other such rows. Keep rows you typed by hand on "
				"another request type, or on a warehouse outside the stock warehouse."
			),
			indicator="orange",
		)


def apply_defaults() -> list[str]:
	"""Fills what the user has not set. Returns the settings it wrote; a second run writes none."""
	written = [name for name, value in SCALAR_DEFAULTS.items() if _set_unsaved(name, value)]
	if _set_usage_stock_entry_type():
		written.append(USAGE_STOCK_ENTRY_TYPES)
	return written


def _set_unsaved(fieldname: str, value) -> bool:
	# `tabSingles` has no `creation` column, so the read must not use the default order.
	if frappe.db.get_value(
		"Singles", {"doctype": BUYING_SETTINGS, "field": fieldname}, "field", order_by=None
	):
		return False
	frappe.db.set_single_value(BUYING_SETTINGS, fieldname, value)
	return True


def _set_usage_stock_entry_type() -> bool:
	"""Adds the "Material Issue" row when the table has no row. A type the site lacks is left for the next run."""
	if frappe.db.exists(
		USAGE_STOCK_ENTRY_TYPE_ROW, {"parent": BUYING_SETTINGS, "parentfield": USAGE_STOCK_ENTRY_TYPES}
	):
		return False
	if not frappe.db.exists("Stock Entry Type", DEFAULT_USAGE_STOCK_ENTRY_TYPE):
		return False
	frappe.get_doc(
		{
			"doctype": USAGE_STOCK_ENTRY_TYPE_ROW,
			"parent": BUYING_SETTINGS,
			"parenttype": BUYING_SETTINGS,
			"parentfield": USAGE_STOCK_ENTRY_TYPES,
			"idx": 1,
			"stock_entry_type": DEFAULT_USAGE_STOCK_ENTRY_TYPE,
		}
	).db_insert()
	return True
