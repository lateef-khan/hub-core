# License: MIT
"""The purchasing section of Buying Settings: its checks, its defaults, and the one-time move from months to days.

Buying Settings is ERPNext's own settings page. This app adds a section to it (`custom_fields.py`) for the
purchasing jobs that follow. Each setting is the user's to change at any time. The defaults go in only
where the user has not decided yet: a field with no stored value, an empty table.
"""

import frappe
from frappe import _

BUYING_SETTINGS = "Buying Settings"

# ERPNext's own lead time and its "Itemwise Recommended Reorder Level" report count in days, so the usage
# settings do too. 180 days is about six months of usage, and an order that covers 30 days is a month's.
DEFAULT_USAGE_DAYS = 180
DEFAULT_COVER_DAYS = 30
DEFAULT_SAFETY_DAYS = 0
DEFAULT_PI_PRICE_TOLERANCE = 5
# The two ways the Item Reorder level and quantity are set. The value is what Buying Settings stores.
# The default writes no Item Reorder row, so a new site keeps ERPNext's own reorder.
REORDER_MODE_ERPNEXT = "ERPNext default"
REORDER_MODE_USAGE = "From usage"
DEFAULT_REORDER_MODE = REORDER_MODE_ERPNEXT
DEFAULT_USAGE_STOCK_ENTRY_TYPE = "Material Issue"

# What the settings were before they were in days: a window and a cover in months, and a mode called "Monthly
# usage". `migrate_month_settings` turns them into the settings above, once.
LEGACY_REORDER_MODE_USAGE = "Monthly usage"
DAYS_PER_MONTH = 30.44
DAY_SETTINGS = ("usage_days", "cover_days", "safety_days")

USAGE_STOCK_ENTRY_TYPES = "usage_stock_entry_types"
USAGE_STOCK_ENTRY_TYPE_ROW = "Usage Stock Entry Type"

# A value with no row in `tabSingles` is one nobody has saved yet. A saved 0 is a row, so it stays.
SCALAR_DEFAULTS = {
	"usage_days": DEFAULT_USAGE_DAYS,
	"reorder_mode": DEFAULT_REORDER_MODE,
	"cover_days": DEFAULT_COVER_DAYS,
	"safety_days": DEFAULT_SAFETY_DAYS,
	"add_lead_time_demand": 1,
	"pi_price_tolerance": DEFAULT_PI_PRICE_TOLERANCE,
}


def validate_buying_settings(settings, method=None) -> None:
	"""The `validate` hook of Buying Settings: the days of the window and of the cover are above 0, the safety
	days and the tolerance are not below 0, and a switch to the From usage reorder mode says what the usage job
	then does to the Item Reorder rows. A site whose Buying Settings does not have the purchasing fields yet is
	not checked."""
	if not settings.meta.has_field("usage_days"):
		return
	for fieldname, label in (
		("usage_days", _("Usage window (days)")),
		("cover_days", _("Order cover (days)")),
	):
		if (settings.get(fieldname) or 0) <= 0:
			frappe.throw(_("{0} must be more than 0.").format(label))
	if (settings.get("safety_days") or 0) < 0:
		frappe.throw(_("Safety days cannot be less than 0."))
	tolerance = settings.get("pi_price_tolerance")
	if tolerance is not None and tolerance < 0:
		frappe.throw(_("PI price tolerance cannot be less than 0."))
	if settings.get("reorder_mode") == REORDER_MODE_USAGE and settings.has_value_changed("reorder_mode"):
		frappe.msgprint(
			_(
				"Reorder Mode is From usage. From the next run the usage job writes the first Purchase row of each "
				"stock Item in the stock warehouse, and removes the other such rows. Keep rows you typed by hand on "
				"another request type, or on a warehouse outside the stock warehouse."
			),
			indicator="orange",
		)


def apply_defaults() -> list[str]:
	"""Fills what the user has not set, after the move from months to days. Returns the settings it wrote; a
	second run writes none."""
	written = migrate_month_settings()
	written += [name for name, value in SCALAR_DEFAULTS.items() if _set_unsaved(name, value)]
	if _set_usage_stock_entry_type():
		written.append(USAGE_STOCK_ENTRY_TYPES)
	return written


def migrate_month_settings() -> list[str]:
	"""A site that ran the settings in months gets the same numbers in days, once. Returns the settings it wrote.

	It runs only while none of the day settings is stored, so it does not run twice and does not override
	what a user set in days. The window and the cover become months x 30.44 days, rounded. The mode "Monthly
	usage" becomes "From usage" with Safety Days equal to the cover days, so the level is the quantity, plus
	the lead-time usage when Add Lead Time Demand is on, plus the Item's Safety Stock. The Item Reorder rows
	stay the same only for items whose Safety Stock is 0. An item with a Safety Stock above 0 gets that amount
	added to its level, and its quantity stays the same. An item with no usage and a Safety Stock above 0
	gets level = qty = Safety Stock, so it can be ordered. The old month values stay in the database and
	nothing reads them.
	"""
	if any(_is_stored(name) for name in DAY_SETTINGS):
		return []
	written = []
	for old, new in (("usage_months", "usage_days"), ("cover_months", "cover_days")):
		days = _months_as_days(_stored_value(old))
		if days:
			frappe.db.set_single_value(BUYING_SETTINGS, new, days)
			written.append(new)
	if _stored_value("reorder_mode") == LEGACY_REORDER_MODE_USAGE:
		cover_days = _months_as_days(_stored_value("cover_months")) or DEFAULT_COVER_DAYS
		frappe.db.set_single_value(BUYING_SETTINGS, "reorder_mode", REORDER_MODE_USAGE)
		frappe.db.set_single_value(BUYING_SETTINGS, "safety_days", cover_days)
		written += ["reorder_mode", "safety_days"]
	return written


def _months_as_days(months) -> int:
	"""Whole days for a stored number of months; 0 for a value that is not there or not a positive number."""
	try:
		return round(float(months) * DAYS_PER_MONTH) if float(months) > 0 else 0
	except TypeError, ValueError:
		return 0


def _is_stored(fieldname: str) -> bool:
	# `tabSingles` has no `creation` column, so the read must not use the default order.
	return bool(
		frappe.db.get_value(
			"Singles", {"doctype": BUYING_SETTINGS, "field": fieldname}, "field", order_by=None
		)
	)


def _stored_value(fieldname: str):
	return frappe.db.get_value(
		"Singles", {"doctype": BUYING_SETTINGS, "field": fieldname}, "value", order_by=None
	)


def _set_unsaved(fieldname: str, value) -> bool:
	if _is_stored(fieldname):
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
