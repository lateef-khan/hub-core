# License: MIT
"""The shop's drawing page of a finished good: `/parts-diagram/<finished_good>` (`website_route_rules` in hooks.py), with
`?drawing=<Exploded View>` to open one of several and `#<callout>` to fly to a callout. The viewer and the buy panel are
parts_diagram.bundle.js; what the page may show is `exploded_view.shop.shop_view`. A finished good the shop shows no drawing
of is "not found"."""

import frappe
from frappe import _

from hub_erp.exploded_view import shop

no_cache = 1
sitemap = 0


def get_context(context):
	finished_good = frappe.form_dict.get("finished_good")
	view = shop.shop_view(finished_good, frappe.form_dict.get("drawing")) if finished_good else None
	if not view:
		raise frappe.DoesNotExistError
	name = view["finished_good_name"] or finished_good
	parts_url = shop.parts_url(finished_good)
	context.no_cache = 1
	context.show_sidebar = False
	context.title = _("Parts diagram")
	context.finished_good_name = name
	context.parts_url = parts_url
	context.parents = [
		{"route": "/", "title": _("Home")},
		{"route": "/all-products", "title": _("All Products")},
		{"route": parts_url, "title": name},
	]
	context.view = view
	context.metatags = {"title": _("Parts diagram · {0}").format(name)}
	return context
