# License: MIT
"""Every Role and Custom DocPerm row Hub Core's own roles get, on a site that has none of them yet.

The expected rows are a literal list taken from main 5144577a, where this same test ran on the code before it moved
into `access/`: the move changes no row. A new Custom DocPerm row starts the way Frappe 16 makes one
(`frappe.permissions.add_permission` sets `read`, and `custom_docperm.json` defaults `export` on)."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.access import hub_roles, override_rights, rights, roles
from hub_erp.service import settings

# The rights of a DocPerm row in Frappe v16 (frappe/core/doctype/docperm/docperm.json).
EVERY_RIGHT = (
	"select", "read", "write", "create", "delete", "submit", "cancel", "amend",
	"mask", "report", "export", "import", "share", "print", "email", "impersonate", "if_owner",
)  # fmt: skip
# What `add_permission` gives a new row.
NEW_ROW = {"read", "export"}

AGENT = "Hub Agent"
DRAFT = {"read", "write", "create"}
READ = {"read"}

AGENT_DRAFTS = (
	"Issue", "Warranty Claim", "Warranty Coverage", "RMA", "Task", "Quotation", "Sales Order", "Material Request",
	"Purchase Order", "Stock Entry", "Delivery Note", "Sales Invoice", "Purchase Receipt",
)  # fmt: skip
AGENT_READS = (
	"Item", "Item Group", "Item Price", "Price List", "Serial No", "Customer", "Customer Group", "Supplier",
	"Supplier Group", "Address", "Contact", "Territory", "Project", "Company", "Account", "Cost Center", "Warehouse",
	"UOM", "Currency", "Sales Taxes and Charges Template", "Purchase Taxes and Charges Template",
	"Payment Terms Template", "Terms and Conditions", "Support Settings", "Stock Settings", "Selling Settings",
	"Buying Settings", "RMA Type", "Warranty Component", "Warranty Use",
)  # fmt: skip

# (DocType, role, permlevel): the rights that are on. Every other right of the row is off.
EXPECTED_PERMS = (
	{(doctype, AGENT, 0): DRAFT for doctype in AGENT_DRAFTS}
	| {(doctype, AGENT, 0): READ for doctype in AGENT_READS}
	| {("Comment", AGENT, 0): {"read", "create"}}
	| {("User", "Hub User Manager", 0): DRAFT, ("User", "Hub User Manager", 1): READ}
	# The Coverage Override (Warranty Claim, permlevel 1): rights are added to a new row, not set.
	| {
		("Warranty Claim", "Maintenance User", 1): NEW_ROW,
		("Warranty Claim", AGENT, 1): NEW_ROW,
		("Warranty Claim", "Maintenance Manager", 1): NEW_ROW | {"write"},
	}
)
# Role: (desk_access, disabled).
EXPECTED_ROLES = {
	AGENT: (0, 0),
	"Hub User Manager": (0, 0),
	"Hub AI Reader": (1, 0),
	"Hub-Staff": (1, 0),
	# ERPNext's own roles, there before: left as they were.
	"Support Team": (1, 0),
	"Maintenance User": (1, 0),
	"Maintenance Manager": (1, 0),
}


class Doc(SimpleNamespace):
	"""A record: fields as attributes. `insert` and `save` store it on the site."""

	def __init__(self, site, values):
		super().__init__(**values)
		self._site = site

	def get(self, field, default=None):
		return getattr(self, field, default)

	def update(self, values):
		self.__dict__.update(values)

	def insert(self, **_kwargs):
		self._site.store(self)
		return self

	def save(self, **_kwargs):
		self._site.store(self)


class Site:
	"""A site with ERPNext's DocTypes and roles, and none of Hub Core's own roles or rights."""

	def __init__(self):
		self.doctypes = {*AGENT_DRAFTS, *AGENT_READS, "Comment", "User"}
		self.records = {
			("Role", name): {"name": name, "role_name": name, "desk_access": 1, "disabled": 0}
			for name in ("Support Team", "Maintenance User", "Maintenance Manager")
		}
		# A row of Hub User Manager on a DocType it has no rights on, made by hand.
		self.records[("Custom DocPerm", "perm-0")] = self._new_row("perm-0", "Item", "Hub User Manager", 0)
		self.defaults = {}

	def _new_row(self, name, doctype, role, permlevel):
		return (
			dict.fromkeys(EVERY_RIGHT, 0)
			| dict.fromkeys(NEW_ROW, 1)
			| {"name": name, "parent": doctype, "role": role, "permlevel": permlevel}
		)

	def store(self, doc):
		values = {key: value for key, value in vars(doc).items() if not key.startswith("_")}
		if doc.doctype == "Role":
			values["name"] = values["role_name"]
		elif doc.doctype == "User":
			values["name"] = values["email"]
		self.records[(doc.doctype, values["name"])] = {**values, "disabled": values.get("disabled", 0)}

	def _rows(self, doctype, filters):
		return [
			values
			for (kind, _), values in self.records.items()
			if kind == doctype and all(values.get(field) == value for field, value in filters.items())
		]

	def exists(self, doctype, name=None):
		if doctype == "DocType":
			return name in self.doctypes
		if isinstance(name, dict):
			return bool(self._rows(doctype, name))
		return (doctype, name) in self.records

	def get_doc(self, doctype, name=None):
		if isinstance(doctype, dict):
			return Doc(self, doctype)
		values = self._rows(doctype, name)[0] if isinstance(name, dict) else self.records[(doctype, name)]
		return Doc(self, {"doctype": doctype, **values})

	def get_all(self, doctype, filters, pluck):
		return [values[pluck] for values in self._rows(doctype, filters)]

	def delete_doc(self, doctype, name):
		del self.records[(doctype, name)]

	def add_permission(self, doctype, role, permlevel=0):
		if not self.exists(
			"Custom DocPerm", {"parent": doctype, "role": role, "permlevel": permlevel, "if_owner": 0}
		):
			name = f"perm-{len(self.records)}"
			self.records[("Custom DocPerm", name)] = self._new_row(name, doctype, role, permlevel)

	def perms(self):
		return {
			(row["parent"], row["role"], row["permlevel"]): {right for right in EVERY_RIGHT if row[right]}
			for (kind, _), row in self.records.items()
			if kind == "Custom DocPerm"
		}

	def roles(self):
		return {
			row["name"]: (row["desk_access"], row["disabled"])
			for (kind, _), row in self.records.items()
			if kind == "Role"
		}


@pytest.fixture
def site():
	site = Site()
	frappe = mock.MagicMock()
	frappe.db.exists.side_effect = site.exists
	frappe.db.get_default.side_effect = site.defaults.get
	frappe.db.set_default.side_effect = site.defaults.__setitem__
	frappe.db.get_single_value.return_value = None
	frappe.get_doc.side_effect = site.get_doc
	frappe.get_all.side_effect = site.get_all
	frappe.delete_doc.side_effect = site.delete_doc
	with (
		mock.patch.object(hub_roles, "frappe", frappe),
		mock.patch.object(roles, "frappe", frappe),
		mock.patch.object(rights, "frappe", frappe),
		mock.patch.object(rights, "add_permission", site.add_permission),
		mock.patch.object(override_rights, "frappe", frappe),
		mock.patch.object(settings, "frappe", frappe),
	):
		yield site


def test_hub_cores_own_roles_get_the_same_rows_as_before_the_move(site):
	hub_roles.ensure_agent_role()
	hub_roles.ensure_hub_api_role()
	hub_roles.ensure_ai_reader_role()
	roles.make_missing_roles(["Hub-Staff", "Support Team"])
	override_rights.apply_override_rights()

	assert site.roles() == EXPECTED_ROLES
	assert site.perms() == EXPECTED_PERMS
