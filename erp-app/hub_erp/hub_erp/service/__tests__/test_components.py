# License: MIT
"""A Warranty Component's save: a row is listed once, and a save that would put an Item in two components is refused,
naming the other. A component may list any Item, a service Item such as the labor too. `component_for` gives an Item its
own component, else the one Support Settings names for unlisted parts."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import components as module


class Row(SimpleNamespace):
	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)


def component(name="Motor", items=(), item_groups=()):
	return Row(name=name, items=list(items), item_groups=list(item_groups))


def throw(message, exc=None):
	raise RuntimeError(message)


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.throw.side_effect = throw
		frappe.get_all.return_value = []
		yield frappe


def refused(doc):
	with pytest.raises(RuntimeError) as error:
		module.check_component(doc)
	return str(error.value)


def other_rows(site, items=(), groups=(), tree=()):
	"""What the site holds: the other components' Items and Item Groups rows, and the Item Group tree."""

	def get_all(doctype, **kwargs):
		if doctype == module.COMPONENT_ITEM:
			return list(items)
		if doctype == module.COMPONENT_ITEM_GROUP:
			return list(groups)
		return list(tree)

	site.get_all.side_effect = get_all


def test_a_component_may_list_a_service_item(site):
	module.check_component(component("Labor", items=[Row(idx=1, item_code="LABOR-HOUR", is_excluded=0)]))
	site.throw.assert_not_called()


def test_an_item_is_listed_once(site):
	rows = [Row(idx=1, item_code="P-FAN", is_excluded=0), Row(idx=2, item_code="P-FAN", is_excluded=1)]
	assert refused(component(items=rows)) == "Row 2 of Items: P-FAN is listed already."


def test_an_item_another_component_lists_is_refused_naming_it(site):
	other_rows(site, items=[Row(parent="Electronics", item_code="P-FAN", is_excluded=0)])
	doc = component(items=[Row(idx=1, item_code="P-FAN", is_excluded=0)])
	assert refused(doc) == "Item P-FAN is in the Warranty Component Electronics already."


def test_a_group_under_one_another_component_lists_is_refused_naming_it(site):
	other_rows(
		site,
		groups=[Row(parent="Frame", item_group="All Item Groups", is_excluded=0)],
		tree=[("All Item Groups", None), ("G - Motor parts", "All Item Groups")],
	)
	doc = component(item_groups=[Row(idx=1, item_group="G - Motor parts", is_excluded=0)])
	assert refused(doc) == (
		"Item Group G - Motor parts is in the Warranty Component Frame already. List it in one of them, or tick "
		"Is Excluded on it in the other."
	)


def test_a_group_the_other_component_excludes_is_kept(site):
	other_rows(
		site,
		groups=[
			Row(parent="Frame", item_group="All Item Groups", is_excluded=0),
			Row(parent="Frame", item_group="G - Motor parts", is_excluded=1),
		],
		tree=[("All Item Groups", None), ("G - Motor parts", "All Item Groups")],
	)
	module.check_component(component(item_groups=[Row(idx=1, item_group="G - Motor parts", is_excluded=0)]))


@pytest.mark.parametrize(
	("own", "unlisted", "expected"),
	[
		("Motor", "Other", "Motor"),
		(None, "Other", "Other"),
		(None, None, None),
	],
)
def test_an_item_takes_its_own_component_else_the_one_for_unlisted_parts(own, unlisted, expected):
	with (
		mock.patch.object(module, "component_of", return_value=own),
		mock.patch.object(module.settings, "unlisted_parts_component", return_value=unlisted),
	):
		assert module.component_for("P-FAN") == expected
