# License: MIT
"""The roles each Hub Core screen or action uses: Hub Core's rows, then each company app's (docs/access.md).

Which ERPNext role works the Service Desk, reviews the agent's drafts or opens Field Service is the company's choice.
Hub Core names a default for each, and those defaults are the role names its code always used, so a site with no company
row keeps them. A company app replaces a row with a function under `hub_erp_role_choices` in its hooks.py that returns
its rows. A row for a key that already has one replaces it, so the last installed app's wins.

Some rows are read on every call (`holds`, the approver, the outage alert). Others feed a record Hub Core makes once,
such as the Service Desk Workspace: a later row change does not reach a site that has the record already.
"""

import frappe

from hub_erp.access.types.role_choice import RoleChoice
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.types.setup_error import SetupError

HOOK = "hub_erp_role_choices"
# Where a request keeps the rows: the portal reads one on every page, so the company apps' rows are gathered once.
REQUEST_KEY = "hub_erp_role_choices"

SERVICE_DESK = "service_desk"
SERVICE_DESK_HOME = "service_desk_home"
CLAIM_REVIEWERS = "claim_reviewers"
VISIT_REVIEWERS = "visit_reviewers"
OVERRIDE_READERS = "override_readers"
WARRANTY_APPROVER = "warranty_approver"
DRAFT_PO_RECIPIENTS = "draft_po_recipients"
OUTAGE_ALERTS = "outage_alerts"
FIELD_SERVICE = "field_service"
SUPPLIER_MONEY = "supplier_money"

# A key whose record holds one role only: Support Settings' Warranty Approver Role is a Link to one Role.
SINGLE = frozenset({WARRANTY_APPROVER})

HUB_CORE_CHOICES = (
	# The roles that see the Service Desk Workspace: ERPNext's `Support Team` works Issues, `Maintenance User` works
	# Warranty Claims (`service/desk/workspace.py`).
	RoleChoice(SERVICE_DESK, ("Support Team", "Maintenance User")),
	# The roles whose home page becomes the Service Desk, when they have none.
	RoleChoice(SERVICE_DESK_HOME, ("Support Team",)),
	# The roles that edit and accept a Warranty Claim the agent drafted (`access/agent/workflows.py`). "Support
	# Team" is not in ERPNext's permissions for Warranty Claim, so its users need that grant.
	RoleChoice(CLAIM_REVIEWERS, ("Maintenance User", "Support Team")),
	# The roles that edit and accept a visit (Task) the agent drafted.
	RoleChoice(VISIT_REVIEWERS, ("Projects User",)),
	# The roles that read a claim's Coverage Override, so they see why a line is free (`access/override_rights.py`).
	RoleChoice(OVERRIDE_READERS, ("Maintenance User",)),
	# Who may give a line under the warranty that the coverage does not cover, while Support Settings names nobody
	# (`service/settings.py`).
	RoleChoice(WARRANTY_APPROVER, ("Maintenance Manager",)),
	# Who gets the "Draft Purchase Orders Ready" bell (`purchasing/reminder_notification.py`).
	RoleChoice(DRAFT_PO_RECIPIENTS, ("Purchase User",)),
	# Who is told that an address service went down (`geolocation/outages.py`).
	RoleChoice(OUTAGE_ALERTS, ("System Manager",)),
	# Who gets the portal's "Field Service" row and the drawer's Portal tile (`service/field_service.py`). A contractor
	# gets them through the role Supplier, which is ERPNext's and not a choice.
	RoleChoice(FIELD_SERVICE, ("Projects User",)),
	# The role of ERPNext's Purchase Orders and Purchase Invoices portal rows (`standard_portal_menu_items`). Who holds it
	# gets Hub Core's Vue pages on those two rows (`service/contractors/money_viewer.py`).
	RoleChoice(SUPPLIER_MONEY, ("Supplier",)),
)

KEYS = frozenset(row.key for row in HUB_CORE_CHOICES)


def choices() -> dict[str, RoleChoice]:
	"""Every row, by key: Hub Core's, then each company app's, in install order. Gathered once a request. Stops on a
	company row whose key Hub Core does not know, that names no role, or that names two roles for a one-role key."""
	found = getattr(frappe.local, REQUEST_KEY, None)
	if found is None:
		found = {row.key: row for row in HUB_CORE_CHOICES}
		for function in hook_functions(HOOK):
			for row in function():
				check(row)
				found[row.key] = row

		setattr(frappe.local, REQUEST_KEY, found)

	return found


def check(row: RoleChoice) -> None:
	if row.key not in KEYS:
		raise SetupError(f"{HOOK} names {row.key}, which is no Hub Core role choice.")

	if not row.roles:
		raise SetupError(f"{HOOK} gives {row.key} no role.")

	if row.key in SINGLE and len(row.roles) > 1:
		raise SetupError(f"{HOOK} gives {row.key} {len(row.roles)} roles; it takes one.")


def roles_for(key: str) -> tuple[str, ...]:
	"""The roles of the row `key`."""
	return choices()[key].roles


def role_for(key: str) -> str:
	"""The one role of a one-role row (`SINGLE`)."""
	return roles_for(key)[0]


def holds(key: str, user: str | None = None) -> bool:
	"""Whether the person, the signed-in one by default, has one of the roles of the row `key`."""
	return not set(roles_for(key)).isdisjoint(frappe.get_roles(user))
