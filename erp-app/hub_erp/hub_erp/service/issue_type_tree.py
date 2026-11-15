# License: MIT
"""Issue Type as a tree, like Warehouse, so the types of cases can sit in groups (Billing > Refund, Technical > Setup).

ERPNext's Issue Type is a flat list with a `description`. Issue keeps its one `issue_type` Link to it, so nothing about
an Issue changes; only the Issue Type DocType gains a tree. A site that installs Hub Core gets it:

- the fields of a tree (`service/custom_fields.py`): `parent_issue_type`, `is_group`, and the hidden `lft`, `rgt` and
  `old_parent` that Frappe's nested set keeps;
- `is_tree`, a DocType-level Property Setter (`apply_issue_type_tree`). A Custom Field cannot switch a DocType's flags;
- the controller (`IssueTypeTree`, `override_doctype_class` in `hooks.py`): ERPNext's own controller plus Frappe's
  `NestedSet`;
- one root group, "All Issue Types", so a new type has a place (`seed_issue_type_root`). Made once; staff rename or
  delete it as they like.

Putting the types a site already has under the root is a one-time job for that site, not code of this app.
"""

import frappe
from erpnext.support.doctype.issue_type.issue_type import IssueType
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.utils.nestedset import NestedSet

ISSUE_TYPE = "Issue Type"
PARENT_FIELD = "parent_issue_type"
ROOT = "All Issue Types"
# Frappe names a DocType-level Property Setter `<DocType>-main-<property>` (property_setter.py `autoname`).
IS_TREE_SETTER = f"{ISSUE_TYPE}-main-is_tree"
# A site default: set once the root group was made.
SEEDED = "hub_erp_issue_type_root_seeded"


class IssueTypeTree(NestedSet, IssueType):
	"""ERPNext's Issue Type with Frappe's nested set. `NestedSet.on_trash` guesses another name for the parent field when
	the class has none, so the class names it."""

	nsm_parent_field = PARENT_FIELD


def apply_issue_type_tree() -> bool:
	"""The `after_install` and `after_migrate` hook for the Issue Type tree. Turns `is_tree` on. Returns True when it did."""
	if not frappe.db.exists("DocType", ISSUE_TYPE) or frappe.db.exists("Property Setter", IS_TREE_SETTER):
		return False

	make_property_setter(ISSUE_TYPE, None, "is_tree", 1, "Check", for_doctype=True)

	return True


def seed_issue_type_root() -> list[str]:
	"""Makes the root group once. Returns what it made."""
	if frappe.db.get_default(SEEDED):
		return []

	made = []
	if not frappe.db.exists(ISSUE_TYPE, ROOT):
		frappe.get_doc({"doctype": ISSUE_TYPE, "name": ROOT, "is_group": 1}).insert(ignore_permissions=True)
		made.append(ROOT)

	frappe.db.set_default(SEEDED, "1")

	return made
