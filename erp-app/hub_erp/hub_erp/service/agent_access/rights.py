# License: MIT
"""What the AI agent's user may do (the rights table of the service design, "AI agent rule").

The agent only opens drafts, so a person has the final say. Its one role, `Hub Agent`, may Read, Create and
Write the records below. It never gets Submit, Cancel, Amend or Delete on any of them: Frappe keeps those
rights apart from Write, so the agent cannot submit what it made. A record that cannot be submitted gets a
Workflow instead (workflows.py), and the edit guard (edit_guard.py) keeps the agent out of a record a person
has taken over.

A DocType that is not on the site is skipped (Warranty Coverage and RMA come with later parts of the
service side), and the next `bench migrate` gives the role its rights on it. A company that wants the agent
to do more, or less, changes the rows in its own app: only the DocTypes below are reset on every run.
"""

from hub_erp.hub_api.rights import ALL_RIGHTS

ROLE = "Hub Agent"
USER = "hub-agent@erp.invalid"

DRAFT = {"read": 1, "write": 1, "create": 1}
READ = {"read": 1}
READ_AND_CREATE = {"read": 1, "create": 1}

# Records the agent drafts, and its Comments on them. A Timesheet is not here: it is a technician's own time.
DRAFTS = (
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
MASTERS = (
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

RIGHTS_BY_DOCTYPE = dict.fromkeys(DRAFTS, DRAFT) | dict.fromkeys(MASTERS, READ) | {"Comment": READ_AND_CREATE}


def wanted_rights(doctype: str) -> dict[str, int]:
	"""Every right of the role's permission row on `doctype`, on or off."""
	return dict.fromkeys(ALL_RIGHTS, 0) | RIGHTS_BY_DOCTYPE[doctype]
