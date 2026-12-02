# License: MIT
"""The Service Desk: the Workspace a service agent lands on, with the Number Cards, quick lists and shortcuts on it.

It is a public Workspace of Quality Management, shown to the roles that work cases and claims, and it is the home
page of the roles that answer cases. Both role lists are rows of the role choices table (`access/choices.py`):
`service_desk` (default `Support Team` and `Maintenance User`) and `service_desk_home` (default `Support Team`).
`apply.py` makes the Workspace once, so a company that moves a card or deletes the Workspace is not put back, and a
later change of the `service_desk` row does not reach a site that has the Workspace already.
"""

import json
from typing import NamedTuple

import frappe

from hub_erp.access.choices import SERVICE_DESK, SERVICE_DESK_HOME, roles_for
from hub_erp.ai_agents.identity import USER_DOMAIN, USER_PREFIX

MODULE = "Hub ERP"
# The framework opens a Workspace inside the sidebar of its module, and Hub ERP has none (`code_only_modules` in hooks.py), so a
# Workspace of Hub ERP opens inside whichever sidebar sorts first, Accounts. The Service Desk is a Workspace of Quality
# Management, whose sidebar holds the service screens and a row for it (navigation/placements.py).
WORKSPACE_MODULE = "Quality Management"
WORKSPACE = "Service Desk"
# `/desk/<slug of the Workspace>`. The framework sends a user whose role has a home page here after sign-in.
HOME_PAGE = "desk/service-desk"

AGENT_DRAFTS = "Agent drafts to review"
OPEN_CASE = ["Open", "Replied"]
OPEN_CLAIM = ["Open", "Work In Progress"]
NOT_FINISHED = ["Completed", "Cancelled"]


class Card(NamedTuple):
	"""A Number Card and its width on the Workspace, in the 12 columns of a row."""

	label: str
	document_type: str
	filters: list[list]
	width: int = 2


# The name of a Number Card is its label.
CARDS = (
	Card("Open cases", "Issue", [["Issue", "status", "in", OPEN_CASE]]),
	Card(
		"Past SLA",
		"Issue",
		[["Issue", "status", "in", OPEN_CASE], ["Issue", "agreement_status", "=", "Failed"]],
	),
	Card("Open claims", "Warranty Claim", [["Warranty Claim", "status", "in", OPEN_CLAIM]]),
	Card(
		"Visits to do",
		"Task",
		[["Task", "warranty_claim", "is", "set"], ["Task", "status", "not in", NOT_FINISHED]],
	),
	# The human review queue of the AI agents: drafts an agent's own user made that no person has taken yet.
	Card(
		AGENT_DRAFTS,
		"Warranty Claim",
		[
			["Warranty Claim", "workflow_state", "=", "Proposed"],
			["Warranty Claim", "owner", "like", f"{USER_PREFIX}%{USER_DOMAIN}"],
		],
		width=4,
	),
)

# A quick list's filter is a JavaScript expression that the browser evaluates, so it can name the signed-in user.
ASSIGNED_TO_ME = '["Issue", "_assign", "like", "%" + frappe.session.user + "%"]'

QUICK_LISTS = (
	{
		"label": "My open cases",
		"document_type": "Issue",
		"quick_list_filter": f'[["Issue", "status", "in", {json.dumps(OPEN_CASE)}], {ASSIGNED_TO_ME}]',
	},
)

# A plan sold with no unit, or with more than one, makes a draft coverage with no serial for a person to finish
# (`coverage.py`). The shortcut counts them and opens that list.
PLANS_TO_FINISH = {
	"label": "Plans to finish",
	"type": "DocType",
	"link_to": "Warranty Coverage",
	"doc_view": "List",
	"stats_filter": json.dumps(
		[["Warranty Coverage", "docstatus", "=", 0], ["Warranty Coverage", "serial_no", "is", "not set"]]
	),
	"format": "{} to finish",
	"color": "Orange",
}

# A visit the assignment rule could not give to a contractor by itself waits for a person (`contractors/offers.py`). The
# shortcut counts them and opens that list.
NEEDS_A_PERSON = {
	"label": "Visits that need a person",
	"type": "DocType",
	"link_to": "Task",
	"doc_view": "List",
	"stats_filter": json.dumps(
		[["Task", "assignment_status", "=", "Needs a Person"], ["Task", "contractor", "is", "not set"]]
	),
	"format": "{} need a person",
	"color": "Red",
}

# A job a contractor finished waits for the office's review (`contractors/review.py`): its Task is Pending Review, or Overdue
# once the ERP's daily job has passed its Review Date (`visits.waiting`). The shortcut counts them and opens the ERP's own Task
# list, which shows how long each one has waited (its last change, and its Review Date).
RESULTS_TO_REVIEW = {
	"label": "Results to review",
	"type": "DocType",
	"link_to": "Task",
	"doc_view": "List",
	"stats_filter": json.dumps(
		[
			["Task", "status", "in", ["Pending Review", "Overdue"]],
			["Task", "review_date", "is", "set"],
			["Task", "contractor", "is", "set"],
		]
	),
	"format": "{} to review",
	"color": "Orange",
}

SHORTCUTS = (
	{"label": "Find a customer", "type": "DocType", "link_to": "Customer", "doc_view": "List"},
	{"label": "New case", "type": "DocType", "link_to": "Issue", "doc_view": "New"},
	{"label": "Warranty claims", "type": "DocType", "link_to": "Warranty Claim", "doc_view": "List"},
	{"label": "Visit calendar", "type": "DocType", "link_to": "Task", "doc_view": "Calendar"},
	{
		"label": "Installed base",
		"type": "Report",
		"link_to": "Installed Base",
		"report_ref_doctype": "Serial No",
	},
	PLANS_TO_FINISH,
	NEEDS_A_PERSON,
	RESULTS_TO_REVIEW,
	{"label": "RMAs", "type": "DocType", "link_to": "RMA", "doc_view": "List"},
)


def desk_roles() -> list[str]:
	"""The roles of the `service_desk` row that the site has."""
	return [role for role in roles_for(SERVICE_DESK) if frappe.db.exists("Role", role)]


def make_workspace_and_cards(roles: list[str]) -> list[str]:
	"""Makes the cards and the Workspace, shown to `roles`, that the site lacks, and gives each `service_desk_home` role
	the Workspace as its home page when it has none. Returns what it made."""
	made = [f"Number Card {card.label}" for card in CARDS if make_card(card)]
	if not frappe.db.exists("Workspace", WORKSPACE):
		make_workspace(roles)
		made.append(f"Workspace {WORKSPACE}")
	made += [f"home page of {role}" for role in roles_for(SERVICE_DESK_HOME) if set_home_page(role)]
	return made


def make_card(card: Card) -> bool:
	if frappe.db.exists("Number Card", card.label):
		return False
	frappe.get_doc(
		{
			"doctype": "Number Card",
			"label": card.label,
			"type": "Document Type",
			"document_type": card.document_type,
			"function": "Count",
			"filters_json": json.dumps(card.filters),
			"is_public": 1,
			"show_percentage_stats": 0,
			"module": MODULE,
		}
	).insert()
	return True


def make_workspace(roles: list[str]) -> None:
	frappe.get_doc(
		{
			"doctype": "Workspace",
			"name": WORKSPACE,
			"title": WORKSPACE,
			"label": WORKSPACE,
			"module": WORKSPACE_MODULE,
			"public": 1,
			"is_hidden": 0,
			"icon": "headset",
			"content": json.dumps(content()),
			"roles": [{"role": role} for role in roles],
			"number_cards": [{"number_card_name": card.label, "label": card.label} for card in CARDS],
			"quick_lists": list(QUICK_LISTS),
			"shortcuts": list(SHORTCUTS),
		}
	).insert()


def content() -> list[dict]:
	"""The Workspace's layout: the cards in a row, the shortcuts, then the two lists side by side."""
	blocks = [header("Service desk", "h4")]
	blocks += [
		{"id": f"card{n}", "type": "number_card", "data": {"number_card_name": card.label, "col": card.width}}
		for n, card in enumerate(CARDS, 1)
	]
	blocks += [{"id": "gap1", "type": "spacer", "data": {"col": 12}}, header("Start here", "h5")]
	blocks += [
		{"id": f"shortcut{n}", "type": "shortcut", "data": {"shortcut_name": row["label"], "col": 4}}
		for n, row in enumerate(SHORTCUTS, 1)
	]
	blocks += [{"id": "gap2", "type": "spacer", "data": {"col": 12}}, header("My work", "h5")]
	blocks += [
		{
			"id": f"list{n}",
			"type": "quick_list",
			"data": {"quick_list_name": row["label"], "col": 12 // len(QUICK_LISTS)},
		}
		for n, row in enumerate(QUICK_LISTS, 1)
	]
	return blocks


def header(text: str, size: str) -> dict:
	html = f'<span class="{size}"><b>{text}</b></span>'
	return {"id": f"header-{text}", "type": "header", "data": {"text": html, "col": 12}}


def set_home_page(role: str) -> bool:
	"""Sets the Workspace as the home page of `role`, unless the role already has one. Returns True when it set it."""
	if not frappe.db.exists("Role", role) or frappe.db.get_value("Role", role, "home_page"):
		return False
	frappe.db.set_value("Role", role, "home_page", HOME_PAGE)
	return True
