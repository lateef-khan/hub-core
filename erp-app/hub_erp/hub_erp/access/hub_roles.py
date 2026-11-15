# License: MIT
"""Hub Core's own roles, their service users, and what each role may do. They are not company choices
(`choices.py`): Hub Core's code is built around them.

Each run sets a role's desk access and its rights again, so a change made by hand to them does not last.

The AI agent, `Hub Agent` (the rights table of the service design, "AI agent rule"). The agent only opens drafts, so a
person has the final say. Its role may Read, Create and Write the records below. It never gets Submit, Cancel, Amend or
Delete on any of them: Frappe keeps those rights apart from Write, so the agent cannot submit what it made. A record
that cannot be submitted gets a Workflow instead (`agent/workflows.py`), and the edit guard (`agent/edit_guard.py`)
keeps the agent out of a record a person has taken over. A DocType that is not on the site is skipped (Warranty Coverage
and RMA come with later parts of the service side), and the next `bench migrate` gives the role its rights on it. A
company that wants the agent to do more, or less, changes the rows in its own app: only the DocTypes below are reset.

The Hub's API user, `Hub User Manager`. It makes, finds and turns off ERPNext users, and nothing else: its one role may
read, create and change User documents at level 0, and read them at level 1. Level 1 read is there because the User
`roles` table is a level 1 field: without it the API returns an empty roles list for every user, and the Desk sweep sees
nobody as Support Team. It also shows the other level 1 fields of User, such as `api_key` and `reset_password_key`.
Password fields are never returned. A read of the roles table alone is later work. Any other row of the role is deleted.

The AI tools' read user, `Hub AI Reader` (`ai_reader/ai_reader_user.py`). Its role has desk access (the ERPNext MCP
endpoint needs it) and no DocType permission rows: none is added and none removed.
"""

from types import MappingProxyType

import frappe

from hub_erp.access.rights import keep_only, set_rights
from hub_erp.access.roles import ensure_own_role

AGENT_ROLE = "Hub Agent"
AGENT_USER = "hub-agent@erp.invalid"

HUB_API_ROLE = "Hub User Manager"
HUB_API_USER = "hub-api@erp.invalid"

AI_READER_ROLE = "Hub AI Reader"
AI_READER_USER = "hub-ai@erp.invalid"

# Read-only: many DocTypes share one of these, so a change made through one DocType would reach them all.
DRAFT = MappingProxyType({"read": 1, "write": 1, "create": 1})
READ = MappingProxyType({"read": 1})
READ_AND_CREATE = MappingProxyType({"read": 1, "create": 1})

# Records the agent drafts, and its Comments on them. A Timesheet is not here: it is a technician's own time.
AGENT_DRAFTS = (
	"Issue",
	"Warranty Claim",
	"Warranty Coverage",
	"RMA",
	"Task",
	"Quotation",
	"Sales Order",
	"Material Request",
	"Purchase Order",
	"Stock Entry",
	"Delivery Note",
	"Sales Invoice",
	"Purchase Receipt",
)

# What a draft links to. Frappe checks a link's target on save, so the agent reads the masters, prices and
# settings and changes none of them.
AGENT_READS = (
	"Item",
	"Item Group",
	"Item Price",
	"Price List",
	"Serial No",
	"Customer",
	"Customer Group",
	"Supplier",
	"Supplier Group",
	"Address",
	"Contact",
	"Territory",
	"Project",
	"Company",
	"Account",
	"Cost Center",
	"Warehouse",
	"UOM",
	"Currency",
	"Sales Taxes and Charges Template",
	"Purchase Taxes and Charges Template",
	"Payment Terms Template",
	"Terms and Conditions",
	"Support Settings",
	"Stock Settings",
	"Selling Settings",
	"Buying Settings",
	"RMA Type",
	"Warranty Component",
	"Warranty Use",
)

AGENT_RIGHTS = (
	dict.fromkeys(AGENT_DRAFTS, DRAFT) | dict.fromkeys(AGENT_READS, READ) | {"Comment": READ_AND_CREATE}
)

# On User, one permission row for each level: the rights that are on. Every other right is off.
HUB_API_RIGHTS = {0: DRAFT, 1: READ}


def ensure_agent_role() -> list[str]:
	"""Makes the agent's role, with no desk access, and gives it its permission row on each DocType of
	`AGENT_RIGHTS` that the site has. Returns what it changed. A row on any other DocType, such as one a company
	app adds, is left alone."""
	changed = [AGENT_ROLE] if ensure_own_role(AGENT_ROLE, desk_access=False) else []
	for doctype, rights in AGENT_RIGHTS.items():
		if frappe.db.exists("DocType", doctype) and set_rights(doctype, AGENT_ROLE, 0, rights):
			changed.append(doctype)
	return changed


def ensure_hub_api_role() -> None:
	"""Makes the Hub API user's role, with no desk access, and gives it its permission rows on User."""
	ensure_own_role(HUB_API_ROLE, desk_access=False)
	keep_only("User", HUB_API_ROLE, HUB_API_RIGHTS)


def ensure_ai_reader_role() -> None:
	"""Makes the AI tools' read role, with desk access."""
	ensure_own_role(AI_READER_ROLE, desk_access=True)
