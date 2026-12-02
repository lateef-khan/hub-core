# License: MIT
"""One row for each route in the sidebar of a portal page (the menu of `/portal`, `/orders` and the like)."""


def update_website_context(context) -> None:
	"""`update_website_context` hook: when two or more rows of the page's sidebar have the same route, keep the first and drop the rest.
	The framework adds every row whose role the person has and does not merge rows with one route (`get_portal_sidebar_items`,
	frappe/website/utils.py), and a Portal Settings row holds one role, so a person with the roles of two rows for one page sees it
	twice (a company's own Portal Settings row for a page Hub Core already lists, for one). The framework builds the sidebar before
	it runs this hook (frappe/website/page_renderers/base_template_page.py). Every other row keeps its place, a row with no route
	stays, and a page with no sidebar is left as it is."""
	rows = context.get("sidebar_items")
	if not rows:
		return

	routes = set()
	kept = []
	for row in rows:
		route = row.get("route")
		if route:
			if route in routes:
				continue

			routes.add(route)

		kept.append(row)

	context.sidebar_items = kept
