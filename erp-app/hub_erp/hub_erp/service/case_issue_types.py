# License: MIT
"""A case has several issue types. A case is ERPNext's Issue, and its built-in `issue_type` is one Link that ERPNext cannot
turn into a multi-pick, so Hub Core hides it and puts a Table MultiSelect, labelled "Issue Type", in its place.

- `issue_types` (a Custom Field, `custom_fields.py`): a Table MultiSelect of the child DocType **Case Issue Type**, which has one
  Link to Issue Type. It sits where `issue_type` sat, and Hub Core's other Issue fields follow it.
- `apply_case_issue_types`: the Property Setters that hide `issue_type` and take it out of the Issue list's standard filters.
- `check_case_issue_types`, the `validate` hook of Issue (`hooks.py`): only a leaf type (`is_group` = 0) may be newly picked, and
  the hidden `issue_type` stays empty. A caller that still writes it has its value moved to `issue_types` (a type that is
  there already is not added twice), so the old name loses no data.
- `cases_with_types`: what the two reports of `hub_erp/report/` read. A case counts once under each type it has.

Cases that had a type before this change are moved by a one-time script of the site, not code of this app
(docs/erp-app/upgrading.md#several-issue-types-on-a-case).
"""

from itertools import batched

import frappe
from frappe import _
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

ISSUE = "Issue"
ISSUE_TYPE = "Issue Type"
CASE_ISSUE_TYPE = "Case Issue Type"
# The hidden built-in Link, and the Table MultiSelect that replaces it.
OLD_FIELD = "issue_type"
FIELD = "issue_types"

# What the old field's Property Setters say: not shown on the form, not a standard filter of the Issue list.
HIDDEN_FIELD_PROPERTIES = {"hidden": 1, "in_standard_filter": 0}

# The row of the cases that have no type, in the two reports.
NOT_SET = "Not set"

# One query reads this many cases' rows, so a report over years of cases never builds one huge `in` list.
CASES_PER_QUERY = 1000


def apply_case_issue_types() -> list[str]:
	"""The `after_install` and `after_migrate` hook that hides `issue_type`. Returns the properties it set; a second run
	returns none."""
	if not frappe.db.exists("DocType", ISSUE):
		return []

	made = []
	for prop, value in HIDDEN_FIELD_PROPERTIES.items():
		current = frappe.db.get_value(
			"Property Setter", {"doc_type": ISSUE, "field_name": OLD_FIELD, "property": prop}, "value"
		)
		if current == str(value):
			continue

		make_property_setter(ISSUE, OLD_FIELD, prop, value, "Check")
		made.append(prop)

	return made


def check_case_issue_types(doc, method=None) -> None:
	"""The `validate` hook of Issue: the hidden `issue_type` is empty and every picked type is a leaf."""
	picked = [row.issue_type for row in doc.get(FIELD) or [] if row.issue_type]

	old = doc.get(OLD_FIELD)
	if old:
		if old not in picked:
			doc.append(FIELD, {"issue_type": old})
			picked.append(old)

		doc.set(OLD_FIELD, None)

	# A group that the case had before is left alone, so a case from before the tree keeps saving until someone picks a leaf.
	before = doc.get_doc_before_save()
	had = {row.issue_type for row in before.get(FIELD) or []} | {before.get(OLD_FIELD)} if before else set()
	new_types = [name for name in picked if name not in had]
	if not new_types:
		return

	groups = frappe.get_all(ISSUE_TYPE, filters={"name": ["in", new_types], "is_group": 1}, pluck="name")
	if groups:
		frappe.throw(
			_("Issue Type {0} is a group. Pick a type inside it.").format(", ".join(sorted(groups))),
			title=_("Not a type"),
		)


def cases_with_types(report_filters) -> list[dict]:
	"""The cases the user may read, opened from `from_date` to `to_date` (and of the `customer` and `priority`, when the
	report names them), each with `types`: its issue types, each once, in the order of its rows. A case with no type has an
	empty list."""
	where: dict = {"opening_date": ["between", [report_filters.from_date, report_filters.to_date]]}
	for name in ("customer", "priority"):
		if report_filters.get(name):
			where[name] = report_filters[name]

	cases = frappe.get_list(
		ISSUE,
		filters=where,
		fields=["name", "status", "opening_date"],
		order_by="opening_date asc, name asc",
		limit_page_length=0,
	)

	types: dict[str, list[str]] = {case.name: [] for case in cases}
	for names in batched(types, CASES_PER_QUERY):
		rows = frappe.get_all(
			CASE_ISSUE_TYPE,
			filters={"parenttype": ISSUE, "parentfield": FIELD, "parent": ["in", names]},
			fields=["parent", "issue_type"],
			order_by="parent asc, idx asc",
		)
		for row in rows:
			if row.issue_type not in types[row.parent]:
				types[row.parent].append(row.issue_type)

	return [{**case, "types": types[case.name]} for case in cases]


def types_of_cases(cases: list[dict]) -> dict[str, list[dict]]:
	"""`cases` grouped by issue type: a case with two types is in two lists. The ones with none are under `NOT_SET`."""
	grouped: dict[str, list[dict]] = {}
	for case in cases:
		for issue_type in case["types"] or [NOT_SET]:
			grouped.setdefault(issue_type, []).append(case)

	return dict(sorted(grouped.items(), key=lambda item: (item[0] == NOT_SET, item[0])))


def label_of(issue_type: str) -> str:
	"""The text of a report row: the type's name (data, not translated), or "Not set" in the user's language."""
	return _(NOT_SET) if issue_type == NOT_SET else issue_type
