# License: MIT
"""The "Warranty and Service" section of Support Settings: its default, and the SLA tracking that turns on with it.

Support Settings is ERPNext's own settings page. This app adds a section to it (`custom_fields.py`). The
setting is the user's to change at any time; the defaults go in only the first time, while nobody has saved
"Warranty Starts On". SLA tracking is ERPNext's own switch (`track_service_level_agreement`, off until someone
turns it on): a Service Level Agreement on Issue or Warranty Claim does nothing while it is off. ERPNext saves
that switch as 0 when the site is made, so a saved 0 cannot tell us that nobody decided; this field can. A site that
saved this field before SLA tracking came with it gets the switch once from `patches/turn_on_sla_tracking.py`.
"""

import frappe

from hub_erp.access.choices import WARRANTY_APPROVER, role_for

SUPPORT_SETTINGS = "Support Settings"

DELIVERY_DATE = "Delivery date"
INVOICE_DATE = "Invoice date"
DEFAULT_STARTS_ON = DELIVERY_DATE
TRACK_SLA = "track_service_level_agreement"
STARTS_ON = "warranty_starts_on"
# Who may give a line under the warranty that the coverage does not cover (`warranty_gate.py`). Blank: the role of the
# table's `warranty_approver` row (`access/choices.py`).
APPROVER_ROLE = "warranty_approver_role"
# The Warranty Component that covers a claim part whose Item is in no component (blank: not covered), and the one whose
# coverage makes an RMA replacement free (blank: any component covering the old unit does).
UNLISTED_PARTS_COMPONENT = "unlisted_parts_component"
FREE_REPLACEMENT_COMPONENT = "free_replacement_component"
DEFAULTS = {STARTS_ON: DEFAULT_STARTS_ON, TRACK_SLA: 1}


def warranty_starts_on() -> str:
	"""When a standard warranty starts: the day of the delivery, or the day of the invoice."""
	return frappe.db.get_single_value(SUPPORT_SETTINGS, "warranty_starts_on") or DEFAULT_STARTS_ON


def approver_role() -> str:
	"""The role that may override the coverage on a Warranty Claim: the setting, else the table's row."""
	return (frappe.db.get_single_value(SUPPORT_SETTINGS, APPROVER_ROLE) or "").strip() or role_for(
		WARRANTY_APPROVER
	)


def unlisted_parts_component() -> str | None:
	"""The component that covers a part that is in no component, or None: such a part is not covered."""
	return frappe.db.get_single_value(SUPPORT_SETTINGS, UNLISTED_PARTS_COMPONENT) or None


def free_replacement_component() -> str | None:
	"""The component whose coverage makes an RMA replacement free, or None: any component covering the old unit."""
	return frappe.db.get_single_value(SUPPORT_SETTINGS, FREE_REPLACEMENT_COMPONENT) or None


def field_service_project() -> str | None:
	"""The Project a new visit goes under, or none."""
	return frappe.db.get_single_value(SUPPORT_SETTINGS, "field_service_project") or None


def apply_defaults() -> list[str]:
	"""Fills the defaults the first time. Returns the settings it wrote; a second run writes none."""
	# A value with no row in `tabSingles` is one nobody has saved yet. `tabSingles` has no `creation`
	# column, so the read must not use the default order.
	if frappe.db.get_value(
		"Singles", {"doctype": SUPPORT_SETTINGS, "field": STARTS_ON}, "field", order_by=None
	):
		return []
	for field, value in DEFAULTS.items():
		frappe.db.set_single_value(SUPPORT_SETTINGS, field, value)
	return list(DEFAULTS)
