# License: MIT
"""The rows of the Contractor Explorer: every contractor with its area, skills and pricing, marked for the visit the
filters describe, ranked by the steps of an assignment rule (`ranking.py`), narrowed and cut into pages. The offers of
an assignment rule rank with the same rows (`offers.py`).

A site has tens or hundreds of contractors, not thousands, so they are all read and ranked here, and a page is a slice
of the ranked list.

The map search: a Near place (a typed address or postal code, else the visit Book visit picks for) gives each contractor
its straight-line distance from there to its office (the Supplier's primary Address), and the list can be sorted by it.
The distance does not narrow or rank the list: the rule's order stays the order until the user sorts.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, getdate, today

from hub_erp.geolocation import settings as geolocation_settings
from hub_erp.geolocation.geocoding.lookup import geocode_text
from hub_erp.geolocation.geocoding.points import points_of
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.geolocation.types.point import Point
from hub_erp.service.contractors import pricing, ranking, settings, skills, visit_skills
from hub_erp.service.contractors.utils.distance import distance

SUPPLIER = "Supplier"
SUPPLIER_GROUP = "Supplier Group"
TASK = "Task"
CUSTOMER = "Customer"
TERRITORY = "Territory"

# The most rows one call sends.
MAX_PAGE_LENGTH = 500

# The columns the text under a heading filters, and the columns a heading click sorts by.
TEXT_COLUMNS = (
	"supplier_name",
	"postal_code_prefixes",
	"territories",
	"skills",
	"missing_skills",
	"left_out",
	"labor_pricing",
	"email_id",
)
SORT_COLUMNS = ("supplier_name", "distance", "visit_fee", "hourly_rate", "estimate")


def parse_filters(filters: str | dict | None) -> dict:
	"""The filters of a call: the page's controls and `columns`, the text under the column headings. `task` is the visit
	Book visit picks for: its Required Skills count too, and its assignment rule ranks the list unless a `rule` is picked.
	`near` is a typed address or postal code the distances are from (else the visit's place)."""
	chosen = frappe.parse_json(filters) if isinstance(filters, str) else dict(filters or {})
	hours = flt(chosen.get("hours"))
	return {
		"postal_code": (chosen.get("postal_code") or "").strip(),
		"near": (chosen.get("near") or "").strip(),
		"territory": chosen.get("territory") or "",
		"item_code": chosen.get("item_code") or "",
		"skill": chosen.get("skill") or "",
		"task": chosen.get("task") or "",
		"dealer": chosen.get("dealer") or "",
		"rule": chosen.get("rule") or "",
		"labor_pricing": chosen.get("labor_pricing") or "",
		"hours": hours if hours > 0 else settings.estimate_hours(),
		"area_only": cint(chosen.get("area_only")),
		"skilled_only": cint(chosen.get("skilled_only")),
		"columns": {
			key: str(text) for key, text in (chosen.get("columns") or {}).items() if str(text).strip()
		},
	}


def page(
	filters: dict,
	start: int,
	page_length: int | None,
	sort_by: str | None,
	sort_order: str,
	steps: ranking.RankingSteps = ranking.DEFAULT_STEPS,
	rule: str = "",
) -> dict:
	"""One page of the rows ranked by `steps`, the steps of `rule`, as the grid that loads more as the user scrolls
	wants it."""
	if sort_by and sort_by not in SORT_COLUMNS:
		frappe.throw(_("The contractors cannot be sorted by {0}.").format(sort_by))
	rows = [row for row in contractor_rows(filters, steps) if passes(row, filters)]
	origin, near_found = near_point(filters)
	unit = geolocation_settings.distance_unit()
	place_rows(rows, origin, unit)

	if sort_by:
		rows = sort_rows(rows, sort_by, sort_order)
	length = min(max(1, cint(page_length) or MAX_PAGE_LENGTH), MAX_PAGE_LENGTH)
	end = start + length
	return {
		"rows": rows[start:end],
		"total": len(rows),
		"next_start": end if end < len(rows) else None,
		"max_page_length": MAX_PAGE_LENGTH,
		"hours": filters["hours"],
		"group": settings.contractor_group(),
		"rule": rule,
		"origin": {"lat": origin.lat, "lng": origin.lng} if origin else None,
		"near_found": near_found,
		"distance_unit": unit,
	}


def near_point(filters: dict) -> tuple[Point | None, bool]:
	"""The place the distances are from, and whether a typed Near was found: a typed address or postal code (asked of the
	geocoder once, then cached), else the visit's place. A provider that does not answer is a Near not found."""
	if filters["near"]:
		try:
			point = geocode_text(filters["near"])
		except ServiceError:
			point = None

		return point, point is not None

	if filters["task"] and frappe.has_permission(TASK, "read", doc=filters["task"]):
		visit = frappe.db.get_value(TASK, filters["task"], ["service_address", "customer"], as_dict=True)
		address = visit and (
			visit.service_address
			or (visit.customer and frappe.db.get_value(CUSTOMER, visit.customer, "customer_primary_address"))
		)

		return (points_of([address]).get(address) if address else None), True

	return None, True


def place_rows(rows: list[dict], origin: Point | None, unit: str) -> None:
	"""Gives each row its office's point (`lat`, `lng`) and its distance from `origin` in `unit`, to one decimal; None where
	either has no point."""
	offices = {
		supplier.name: supplier.supplier_primary_address
		for supplier in frappe.get_all(
			SUPPLIER,
			filters={"name": ("in", [row["supplier"] for row in rows])},
			fields=["name", "supplier_primary_address"],
		)
	}
	places = points_of(offices.values())

	for row in rows:
		home = places.get(offices.get(row["supplier"]))
		row["lat"] = home.lat if home else None
		row["lng"] = home.lng if home else None
		row["distance"] = round(distance(origin, home, unit), 1) if origin and home else None


def sort_rows(rows: list[dict], sort_by: str, sort_order: str) -> list[dict]:
	"""Sorted by one column, over the ranked order; a blank value last either way."""
	present = [row for row in rows if row.get(sort_by) not in (None, "")]
	blank = [row for row in rows if row.get(sort_by) in (None, "")]
	text = sort_by == "supplier_name"
	present.sort(key=lambda row: row[sort_by].lower() if text else row[sort_by], reverse=sort_order == "desc")
	return present + blank


def passes(row: dict, filters: dict) -> bool:
	if filters["area_only"] and not row["serves_area"]:
		return False
	if filters["skilled_only"] and row["missing_skills"]:
		return False
	if filters["labor_pricing"] and row["labor_pricing"] != filters["labor_pricing"]:
		return False
	for column, text in filters["columns"].items():
		if column in TEXT_COLUMNS and text.strip().lower() not in str(row.get(column) or "").lower():
			return False
	return True


def contractor_rows(filters: dict, steps: ranking.RankingSteps = ranking.DEFAULT_STEPS) -> list[dict]:
	"""Every enabled contractor, marked for the dealer, the area and the skills of the filters, ranked by `steps`: those
	the steps keep, then those they leave out, each with why in `left_out`."""
	group = settings.contractor_group()
	if not group:
		return []
	suppliers = frappe.get_all(
		SUPPLIER,
		filters={"supplier_group": ["in", groups_under(group)], "disabled": 0},
		fields=[
			"name",
			"supplier_name",
			"postal_code_prefixes",
			"labor_pricing",
			"email_id",
			"default_price_list",
		],
	)
	if not suppliers:
		return []
	names = [supplier.name for supplier in suppliers]
	territories = _child_values("Territory Item", "contractor_territories", "territory", names)
	owned = _child_values("Contractor Skill", "contractor_skills", "skill", names)
	area = territory_chain(filters["territory"])
	required = required_skills(filters)
	needs_must = any(importance != skills.NICE for _skill, importance in required)
	dealer_rows = preferred_rows(filters["dealer"])
	length = steps.postal_prefix_length
	prices = read_prices(suppliers)
	rows = []
	for supplier in suppliers:
		served_by_code = ranking.postal_match(
			ranking.prefixes_of(supplier.postal_code_prefixes), filters["postal_code"], length
		)
		served_in = ranking.territory_match(territories.get(supplier.name, []), area)
		fit = skills.fit(owned.get(supplier.name, []), required)
		row = {
			"key": supplier.name,
			"supplier": supplier.name,
			"supplier_name": supplier.supplier_name or supplier.name,
			"preferred": ranking.preferred_priority(
				dealer_rows, supplier.name, filters["postal_code"], area, length
			),
			"serves_area": served_by_code or served_in,
			"has_skills": int(needs_must and fit.has_must),
			"missing_skills": ", ".join(fit.missing),
			"nice_count": len(fit.nice),
			"labor_pricing": supplier.labor_pricing or "",
			"postal_code_prefixes": ", ".join(ranking.prefixes_of(supplier.postal_code_prefixes)),
			"territories": ", ".join(territories.get(supplier.name, [])),
			"skills": ", ".join(owned.get(supplier.name, [])),
			"skill_names": owned.get(supplier.name, []),
			"email_id": supplier.email_id or "",
			**priced(supplier, prices.get(supplier.name, {}), filters["hours"]),
		}
		rows.append(row)
	kept, out = ranking.rank(rows, steps)
	return kept + [{**row, "left_out": _(row["left_out"])} for row in out]


def preferred_rows(dealer: str) -> list[dict]:
	"""The Preferred Contractor rows of a Customer: the visit's own customer, or the unit's dealer."""
	if not dealer:
		return []
	return frappe.get_all(
		"Preferred Contractor",
		filters={"parenttype": "Customer", "parentfield": "preferred_contractors", "parent": dealer},
		fields=["contractor", "priority", "postal_code_prefixes", "territory"],
		order_by="idx asc",
	)


def required_skills(filters: dict) -> list[tuple[str, str]]:
	"""The skills the visit of the filters needs: the visit's own rows, its model's skills, and the one skill picked as a
	must-have."""
	required = visit_skills.required_of(filters["task"]) if filters["task"] else []
	required = skills.merge(
		required, visit_skills.model_skills_of(filters["item_code"]), settings.model_skill_importance()
	)
	return skills.merge(required, [filters["skill"]], skills.MUST)


def priced(supplier, found: dict, hours: float) -> dict:
	"""The pricing columns of one contractor: its visit fee and hourly rate, the estimate and the words for both."""
	fee_price, rate_price = found.get("fee"), found.get("rate")
	currency = (fee_price or rate_price or {}).get("currency") or ""
	visit_fee = flt(fee_price["price_list_rate"]) if fee_price else None
	hourly_rate = flt(rate_price["price_list_rate"]) if rate_price else None
	fee = fmt_money(visit_fee, currency=currency) if visit_fee is not None else ""
	rate = fmt_money(hourly_rate, currency=currency) if hourly_rate is not None else ""
	method = supplier.labor_pricing or ""
	return {
		"visit_fee": visit_fee,
		"hourly_rate": hourly_rate,
		"currency": currency,
		"estimate": pricing.estimate(method, visit_fee, hourly_rate, hours),
		"pricing": pricing.pricing_text(method, fee, rate),
		"estimate_basis": pricing.estimate_basis(method, fee, rate, hours),
	}


def priced_contractor(contractor: str, hours: float):
	"""The contractor's Supplier row, and its pricing columns (`priced`) for a visit of `hours`."""
	supplier = frappe.db.get_value(
		SUPPLIER, contractor, ["name", "labor_pricing", "default_price_list"], as_dict=True
	)

	return supplier, priced(supplier, read_prices([supplier]).get(supplier.name, {}), hours)


def read_prices(suppliers: list) -> dict:
	"""`{supplier: {"fee": Item Price, "rate": Item Price}}` from each contractor's Price List, valid today."""
	items = {"fee": settings.visit_fee_item(), "rate": settings.labor_hour_item()}
	lists = sorted({supplier.default_price_list for supplier in suppliers if supplier.default_price_list})
	codes = [code for code in items.values() if code]
	if not lists or not codes:
		return {}
	prices = frappe.get_all(
		"Item Price",
		filters={"price_list": ["in", lists], "item_code": ["in", codes], "buying": 1},
		fields=[
			"price_list",
			"item_code",
			"price_list_rate",
			"currency",
			"supplier",
			"valid_from",
			"valid_upto",
		],
	)
	for price in prices:
		price["valid_from"] = getdate(price["valid_from"]) if price.get("valid_from") else None
		price["valid_upto"] = getdate(price["valid_upto"]) if price.get("valid_upto") else None
	on = getdate(today())
	found = {}
	for supplier in suppliers:
		if not supplier.default_price_list:
			continue
		found[supplier.name] = {
			kind: pricing.choose_price(prices, supplier.default_price_list, code, supplier.name, on)
			for kind, code in items.items()
			if code
		}
	return found


def groups_under(group: str) -> list[str]:
	"""The group and every group under it."""
	lft, rgt = frappe.db.get_value(SUPPLIER_GROUP, group, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return [group]
	return frappe.get_all(SUPPLIER_GROUP, filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name")


def territory_chain(territory: str) -> list[str]:
	"""The territory, then each territory above it, nearest first."""
	if not territory:
		return []
	lft, rgt = frappe.db.get_value(TERRITORY, territory, ["lft", "rgt"]) or (None, None)
	if lft is None:
		return [territory]
	return frappe.get_all(
		TERRITORY, filters={"lft": ["<=", lft], "rgt": [">=", rgt]}, order_by="lft desc", pluck="name"
	)


def _child_values(doctype: str, parentfield: str, field: str, parents: list[str]) -> dict[str, list[str]]:
	found: dict[str, list[str]] = {}
	for row in frappe.get_all(
		doctype,
		filters={"parenttype": SUPPLIER, "parentfield": parentfield, "parent": ["in", parents]},
		fields=["parent", field],
		order_by="idx asc",
	):
		if row[field]:
			found.setdefault(row["parent"], []).append(row[field])
	return found
