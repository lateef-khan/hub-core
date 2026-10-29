# License: MIT
"""Warranty terms: what an Item's warranty gives each component of a unit, for each use.

A company lists its **Warranty Components** (a frame, a motor, the labor...) and its **Warranty Uses** (home or business
use...). An Item's **Warranty Terms** table (`warranty_terms`, an Item Warranty Term per row) gives a component days or a
lifetime, for one use or for any. An Item with no terms gives its two old periods (`warranty_period`,
`warranty_labor_period`, or a plan's) to the default Parts and Labor components, so an Item set up before terms keeps its
warranty. The rule is `rule.terms_of`; these read what it needs.

- `terms_of(item_code, use)`: the Item's terms for a use.
- `uses_of(item_code)`: the uses its terms name. The Register dialog asks for one when there are two or more.
- `use_types(uses)`: the Customer Type each use is for, so a coverage made with no use takes the buyer's.
- `default_components()`: the default Parts and Labor components.
- `component_of_item(item_code)`: the component a part falls under on a claim, by its Item Group.
- `check_terms`: the Item's `validate` hook. A component has one row for each use.
- `seed_components`: the components a site starts with, "Parts" and "Labor", each the default of its kind.
"""

import frappe
from frappe import _
from frappe.utils.nestedset import get_ancestors_of

from hub_erp.service import rule
from hub_erp.service.types.default_components import DefaultComponents
from hub_erp.service.types.term import Term

ITEM = "Item"
TERM = "Item Warranty Term"
TERMS_FIELD = "warranty_terms"
WARRANTY_COMPONENT = "Warranty Component"
WARRANTY_USE = "Warranty Use"
ITEM_GROUP = "Item Group"
COMPONENT_ITEM_GROUP = "Warranty Component Item Group"
PARTS = "Parts"
LABOR = "Labor"
# A site default holding how many batches of starting components were made.
COMPONENTS_SEEDED = "hub_erp_warranty_components_seeded"
STARTING_COMPONENT_BATCHES = (
	(
		{"component_name": "Parts", "kind": PARTS, "is_default": 1},
		{"component_name": "Labor", "kind": LABOR, "is_default": 1},
	),
)


def term_rows(item_code: str) -> list:
	"""The rows of the Item's Warranty Terms, in the order of its table."""
	return frappe.get_all(
		TERM,
		filters={"parenttype": ITEM, "parentfield": TERMS_FIELD, "parent": item_code},
		fields=rule.TERM_FIELDS,
		order_by="idx asc",
	)


def terms_of(item_code: str, use: str | None = None) -> list[Term]:
	"""What the Item's warranty gives each component for `use` (`rule.terms_of`). Empty: it gives no warranty."""
	item = frappe.get_cached_value(ITEM, item_code, rule.ITEM_FIELDS, as_dict=True) or {}
	return rule.terms_of(item, term_rows(item_code), use, default_components())


def uses_of(item_code: str) -> list[str]:
	"""The uses the Item's terms name, in the order of its table."""
	return rule.uses_of(term_rows(item_code))


def use_types(uses: list[str]) -> dict[str, str]:
	"""The Customer Type each of the uses is for (its `customer_type`), for the uses that name one."""
	return dict(
		frappe.get_all(
			WARRANTY_USE,
			filters={"name": ("in", uses), "customer_type": ("is", "set")},
			fields=["name", "customer_type"],
			as_list=True,
		)
	)


def default_components(required: bool = False) -> DefaultComponents:
	"""The default Parts and Labor components. With `required`, a kind with no default is refused."""
	defaults = DefaultComponents(parts=_default_of(PARTS), labor=_default_of(LABOR))
	if required:
		for kind, name in ((PARTS, defaults.parts), (LABOR, defaults.labor)):
			if not name:
				frappe.throw(_("Tick Is Default on a Warranty Component of the kind {0}.").format(_(kind)))
	return defaults


def component_of_item(item_code: str | None) -> str | None:
	"""The Warranty Component a part of `item_code` falls under on a claim: the one that lists its Item Group, or the
	nearest group above it (`rule.component_of_groups`); else the default Parts."""
	default = _default_of(PARTS)
	group = frappe.get_cached_value(ITEM, item_code, "item_group") if item_code else None
	if not group:
		return default
	groups = [group, *get_ancestors_of(ITEM_GROUP, group, order_by="lft desc")]
	listed = frappe.get_all(
		COMPONENT_ITEM_GROUP,
		filters={"parenttype": WARRANTY_COMPONENT, "item_group": ("in", groups)},
		fields=["item_group", "parent"],
		as_list=True,
	)
	return rule.component_of_groups(groups, dict(listed), default)


def _default_of(kind: str) -> str | None:
	return frappe.db.get_value(WARRANTY_COMPONENT, {"kind": kind, "is_default": 1}, "name")


def check_terms(doc, method=None) -> None:
	"""The `validate` hook of Item: each component has one row for each use (and one for any use), and a lifetime row
	has no days."""
	seen = set()
	for row in doc.get(TERMS_FIELD) or []:
		key = (row.component, row.use or None)
		if key in seen:
			frappe.throw(
				_("Row {0} of Warranty Terms: {1} has a row for {2} already.").format(
					row.idx, row.component, row.use or _("any use")
				)
			)
		seen.add(key)
		if row.lifetime:
			row.days = 0


def seed_components() -> list[str]:
	"""Makes each batch of starting components once. A component that exists by that name is left as it is. Returns the
	components it made."""
	seeded = int(frappe.db.get_default(COMPONENTS_SEEDED) or 0)
	made = []
	for batch in STARTING_COMPONENT_BATCHES[seeded:]:
		for values in batch:
			if frappe.db.exists(WARRANTY_COMPONENT, values["component_name"]):
				continue
			# A company that made its own default of this kind before keeps it.
			default = values["is_default"] and not _default_of(values["kind"])
			frappe.get_doc({"doctype": WARRANTY_COMPONENT, **values, "is_default": int(default)}).insert(
				ignore_permissions=True
			)
			made.append(values["component_name"])
	if seeded < len(STARTING_COMPONENT_BATCHES):
		frappe.db.set_default(COMPONENTS_SEEDED, str(len(STARTING_COMPONENT_BATCHES)))
	return made
