# License: MIT
"""Where each Hub ERP screen sits in the ERP's own menus (v16).

The Hub ERP module has no menu of its own. Each screen is a row in the sidebar of the ERP module that holds that kind of
work: Item Explorer and Exploded View in Stock, the service screens beside Maintenance Schedule and Maintenance Visit in
Quality, the settings in Setup's Settings section. `navigation/apply.py` writes them as the site's layer
over those sidebars, so the ERP's own rows stay as the ERP ships them.

Support is retired in v16 (its tile is hidden in the ERP's dock), and its sidebar was where Warranty Claim lived.
Quality's Maintenance section is where v16 keeps Maintenance Schedule and Maintenance Visit, so the warranty and
service work goes there too.

Traces sits in the framework's System sidebar, in its Jobs section, right below Scheduled Job Log: the page shows
the runs of the jobs that section lists. AI Agents (the AI Agent list) goes right below Traces, then AI Jobs (AI Job
Settings, each job's Open WebUI or Agno switch).
"""

from typing import NamedTuple

STOCK = "Stock"
QUALITY = "Quality Management"
SETUP = "Setup"
ACCOUNTS = "Accounts"
INTEGRATIONS = "Integrations"
SYSTEM = "System"


class Row(NamedTuple):
	"""One sidebar row: the DocType, Page or Report it opens, the label it shows, and a Lucide icon (a row
	inside a section has none, as the ERP's own rows do)."""

	link_type: str
	link_to: str
	label: str
	icon: str | None = None


class Placement(NamedTuple):
	"""Rows that go right after the row `after_type` `after_to`, and inside its section when `child` is set.
	When the ERP no longer has that row, they go at the end of the sidebar."""

	after_type: str
	after_to: str
	child: bool
	rows: tuple[Row, ...]


# The sidebars are named by the Module Def that holds them. Each module's rows go in the order given.
PLACEMENTS: dict[str, tuple[Placement, ...]] = {
	STOCK: (
		# Beside Item, Stock Entry and the other main screens, ahead of the Reports section.
		Placement(
			"DocType",
			"Delivery Note",
			False,
			(
				Row("Page", "item-explorer", "Item Explorer", "package-search"),
				Row("DocType", "Exploded View", "Exploded View", "boxes"),
			),
		),
		Placement("Report", "Stock Analytics", True, (Row("Report", "Same Spec Items", "Same Spec Items"),)),
		# A fulfillment point is a kind of outbound work at a warehouse, so it goes beside Warehouse in Setup.
		Placement("DocType", "Warehouse", True, (Row("DocType", "Fulfillment Point", "Fulfillment Point"),)),
	),
	QUALITY: (
		# The service agent's home, at the top of the sidebar beside Quality's own workspace row.
		Placement(
			"Workspace", "Quality", False, (Row("Workspace", "Service Desk", "Service Desk", "headset"),)
		),
		Placement(
			"DocType",
			"Maintenance Visit",
			True,
			(
				Row("DocType", "Issue", "Issue"),
				Row("DocType", "Task", "Task"),
				Row("DocType", "Warranty Claim", "Warranty Claim"),
				Row("DocType", "Warranty Coverage", "Warranty Coverage"),
				Row("DocType", "RMA", "RMA"),
				Row("Page", "contractor-explorer", "Contractor Explorer"),
				Row("DocType", "Assignment Offer", "Assignment Offer"),
			),
		),
		Placement(
			"Report",
			"Maintenance Schedules",
			True,
			(
				Row("Report", "Installed Base", "Installed Base"),
				Row("Report", "Service History", "Service History"),
				Row("Report", "Issue Summary by Issue Type", "Issue Summary by Issue Type"),
				Row("Report", "Issue Analytics by Issue Type", "Issue Analytics by Issue Type"),
			),
		),
		Placement(
			"DocType",
			"Quality Feedback Template",
			True,
			(
				Row("DocType", "Issue Type", "Issue Type"),
				Row("DocType", "Issue Priority", "Issue Priority"),
				Row("DocType", "RMA Type", "RMA Type"),
				Row("DocType", "Resolution Type", "Resolution Type"),
				Row("DocType", "Warranty Component", "Warranty Component"),
				Row("DocType", "Warranty Use", "Warranty Use"),
				Row("DocType", "Service Skill", "Service Skill"),
				Row("DocType", "Assignment Rule", "Assignment Rule"),
			),
		),
	),
	# Tax Group beside Tax Rule in the Taxes section (v16's Accounts sidebar has no Tax Category row to sit by).
	ACCOUNTS: (Placement("DocType", "Tax Rule", True, (Row("DocType", "Tax Group", "Tax Group"),)),),
	# The tax service goes after the last of the framework's top-level rows, Webhook. Geolocation Settings, the other settings
	# page of a provider that is picked from a list, goes right after Tax Service, so a site that has Tax Service
	# already gets it in the same place. Tracking Settings, the third, goes right after Geolocation.
	INTEGRATIONS: (
		Placement(
			"DocType",
			"Webhook",
			False,
			(Row("DocType", "Tax Service Settings", "Tax Service", "receipt-text"),),
		),
		Placement(
			"DocType",
			"Tax Service Settings",
			False,
			(Row("DocType", "Geolocation Settings", "Geolocation", "map-pin"),),
		),
		Placement(
			"DocType",
			"Geolocation Settings",
			False,
			(Row("DocType", "Tracking Settings", "Tracking", "truck"),),
		),
	),
	SYSTEM: (
		Placement(
			"DocType",
			"Scheduled Job Log",
			True,
			(
				Row("Page", "traces", "Traces"),
				Row("DocType", "AI Agent", "AI Agents"),
				Row("DocType", "AI Job Settings", "AI Jobs"),
			),
		),
	),
	SETUP: (
		Placement(
			"DocType",
			"Stock Reposting Settings",
			True,
			(
				Row("DocType", "Item Explorer Settings", "Item Explorer"),
				Row("DocType", "Exploded View Settings", "Exploded View"),
				Row("DocType", "External Apps Settings", "External Apps"),
				Row("DocType", "Shop Catalog Settings", "Shop Catalog"),
				Row("DocType", "Shop Finished Good Filter Settings", "Shop Finished Good Filter"),
				Row("DocType", "File Document Type", "File Document Type"),
				Row("DocType", "Map Settings", "Map Settings"),
			),
		),
	),
}
