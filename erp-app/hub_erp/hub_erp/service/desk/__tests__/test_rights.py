# License: MIT

from unittest import mock

import pytest

from hub_erp.service.desk import rights as module

LEGACY_MADE = "hub_erp_support_team_rights_made"


class Site:
	"""A site's Support Team rows in Custom DocPerm, and its site defaults."""

	def __init__(self, doctypes=None, role=True, rows=None, defaults=None):
		self.doctypes = set(
			doctypes
			if doctypes is not None
			else ["Customer", "Customer Group", "Territory", "Serial No", "Support Settings"]
		)
		self.role = role
		self.rows = {doctype: dict(rights) for doctype, rights in (rows or {}).items()}
		self.defaults = dict(defaults or {})

	def exists(self, doctype, name=None):
		if doctype == "Role":
			return self.role
		if doctype == "DocType":
			return name in self.doctypes
		return name["parent"] in self.rows

	def add_permission(self, doctype, role, permlevel):
		assert (role, permlevel) == ("Support Team", 0)
		self.rows[doctype] = {}

	def get_doc(self, doctype, row):
		return Row(self.rows[row["parent"]])

	def rights(self, doctype):
		return sorted(right for right, given in self.rows.get(doctype, {}).items() if given)


class Row:
	def __init__(self, rights):
		self.rights = rights

	def get(self, right):
		return self.rights.get(right)

	def update(self, values):
		self.rights.update(values)

	def save(self):
		pass


@pytest.fixture
def site(request):
	site = Site(**getattr(request, "param", {}))
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "add_permission", side_effect=site.add_permission),
	):
		frappe.db.exists.side_effect = site.exists
		frappe.db.get_default.side_effect = site.defaults.get
		frappe.db.set_default.side_effect = site.defaults.__setitem__
		frappe.get_doc.side_effect = site.get_doc
		frappe.scrub.side_effect = lambda name: name.lower().replace(" ", "_")
		yield site


def test_support_team_may_make_a_customer_and_read_what_its_form_links_to(site):
	module.apply_support_team_rights()

	assert site.rights("Customer") == ["create", "read", "write"]
	assert site.rights("Customer Group") == ["read"]
	assert site.rights("Territory") == ["read"]


def test_the_rights_it_had_before_are_still_given(site):
	module.apply_support_team_rights()

	assert site.rights("Serial No") == ["create", "read", "write"]
	assert site.rights("Support Settings") == ["read"]


def test_it_returns_the_doctypes_it_changed(site):
	assert module.apply_support_team_rights() == [
		"Support Settings",
		"Serial No",
		"Customer",
		"Customer Group",
		"Territory",
	]


@pytest.mark.parametrize(
	"site",
	[
		{
			"defaults": {LEGACY_MADE: "1"},
			"rows": {"Serial No": {"read": 1}, "Support Settings": {}},
		}
	],
	indirect=True,
)
def test_a_site_that_made_the_first_rights_gets_the_new_ones_and_keeps_its_company_choices(site):
	assert module.apply_support_team_rights() == ["Customer", "Customer Group", "Territory"]

	assert site.rights("Customer") == ["create", "read", "write"]
	assert site.rights("Serial No") == ["read"]
	assert site.rights("Support Settings") == []


def test_a_second_run_gives_back_nothing_a_company_took_away(site):
	module.apply_support_team_rights()
	site.rows["Customer"]["create"] = 0

	assert module.apply_support_team_rights() == []
	assert site.rights("Customer") == ["read", "write"]


@pytest.mark.parametrize(
	"site",
	[{"rows": {"Customer": {"read": 1, "delete": 1, "export": 1}}}],
	indirect=True,
)
def test_a_right_the_role_already_has_is_not_taken_away(site):
	module.apply_support_team_rights()

	assert site.rights("Customer") == ["create", "delete", "export", "read", "write"]


@pytest.mark.parametrize("site", [{"doctypes": ["Customer"]}], indirect=True)
def test_a_doctype_the_site_lacks_is_made_when_it_comes(site):
	assert module.apply_support_team_rights() == ["Customer"]

	site.doctypes.add("Territory")

	assert module.apply_support_team_rights() == ["Territory"]
	assert site.rights("Territory") == ["read"]


@pytest.mark.parametrize("site", [{"role": False}], indirect=True)
def test_a_site_without_the_role_is_left_alone(site):
	assert module.apply_support_team_rights() == []
	assert site.rows == {}
	assert site.defaults == {}
