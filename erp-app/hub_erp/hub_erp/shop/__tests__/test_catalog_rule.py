# License: MIT

import json
from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import catalog_rule as module
from hub_erp.shop.catalog_rule import Counts, Row, Rule, WebsiteItemState

RULE = Rule((Row(("Treadmill Parts", "Belts")),), "Standard Selling")


def state(name, published, marked):
	return WebsiteItemState(name, published, marked)


@pytest.mark.parametrize(
	("wanted", "website_item", "expected"),
	[
		(True, None, "create"),
		(False, None, None),
		(True, state("WI-1", False, True), "publish"),
		(True, state("WI-1", True, True), None),
		(False, state("WI-1", True, True), "unpublish"),
		(False, state("WI-1", False, True), None),
		# A Website Item that a person made is never changed, in the rule or out of it.
		(True, state("WI-1", False, False), None),
		(False, state("WI-1", True, False), None),
	],
)
def test_what_the_rule_does_to_one_website_item(wanted, website_item, expected):
	assert module.action_for(wanted, website_item) == expected


def test_the_plan_over_six_items():
	wanted = {"A", "B", "C", "D"}
	website_items = {
		"A": state("WI-A", True, True),  # in the rule, listed: nothing
		"B": state("WI-B", False, True),  # in the rule, rule-made but hidden: publish
		"C": state("WI-C", True, False),  # in the rule, made by a person: nothing
		"E": state("WI-E", True, True),  # left the rule, rule-made: unpublish
		"F": state("WI-F", True, False),  # not in the rule, made by a person: nothing
	}

	assert module.plan(wanted, website_items) == {"B": "publish", "D": "create", "E": "unpublish"}


@pytest.mark.parametrize(
	("wanted", "website_item", "warehouse", "expected"),
	[
		(True, None, "Spirit Warehouse", "create"),
		# A marked Website Item with no warehouse gets one, listed or hidden, in the rule or out.
		(True, state("WI-1", True, True), "Spirit Warehouse", "fill_warehouse"),
		(False, state("WI-1", False, True), "Spirit Warehouse", "fill_warehouse"),
		# Publishing comes first: the same save fills the warehouse too.
		(True, state("WI-1", False, True), "Spirit Warehouse", "publish"),
		# A warehouse that is there stays, and an empty setting changes nothing.
		(True, WebsiteItemState("WI-1", True, True, "Other"), "Spirit Warehouse", None),
		(True, state("WI-1", True, True), None, None),
		# A person's Website Item is never touched.
		(True, state("WI-1", True, False), "Spirit Warehouse", None),
	],
)
def test_the_rule_fills_the_website_warehouse_only_of_a_marked_website_item_with_none(
	wanted, website_item, warehouse, expected
):
	assert module.action_for(wanted, website_item, warehouse) == expected


def saved_row(item_groups="", item_filters="", parent_filters=""):
	return SimpleNamespace(item_groups=item_groups, item_filters=item_filters, parent_filters=parent_filters)


def test_the_rule_reads_the_website_warehouse_of_the_settings():
	settings = SimpleNamespace(
		rows=[saved_row("Belts")], only_items_with_a_price=0, website_warehouse="Spirit Warehouse"
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "with_subgroups", return_value=["Belts"]),
	):
		frappe.get_cached_doc.return_value = settings

		assert module.read_rule() == Rule((Row(("Belts",)),), None, "Spirit Warehouse")


def test_no_rows_is_a_rule_that_is_off():
	settings = SimpleNamespace(rows=[], only_items_with_a_price=1, website_warehouse="")
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_cached_doc.return_value = settings

		assert module.read_rule() is None


def test_only_items_with_a_price_needs_the_price_list_of_webshop_settings():
	settings = SimpleNamespace(rows=[saved_row("Belts")], only_items_with_a_price=1, website_warehouse="")
	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(module, "_", side_effect=str):
		frappe.get_cached_doc.return_value = settings
		frappe.db.get_single_value.return_value = None
		frappe.throw.side_effect = RuntimeError("thrown")

		with pytest.raises(RuntimeError, match="thrown"):
			module.read_rule()


def test_the_rule_is_the_groups_with_their_subgroups_and_the_shop_price_list():
	settings = SimpleNamespace(rows=[saved_row("Belts")], only_items_with_a_price=1, website_warehouse="")
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "with_subgroups", return_value=["Belts", "Drive Belts"]) as subgroups,
	):
		frappe.get_cached_doc.return_value = settings
		frappe.db.get_single_value.return_value = "Standard Selling"

		assert module.read_rule() == Rule((Row(("Belts", "Drive Belts")),), "Standard Selling")
		subgroups.assert_called_once_with(["Belts"])


FILTER = '[["Item", "brand", "in", ["Spirit", "Xterra"]]]'


def test_a_row_keeps_its_filters_and_a_row_with_no_groups_takes_any_group():
	settings = SimpleNamespace(
		rows=[saved_row("", FILTER, ""), saved_row("Spare Parts", "", FILTER)],
		only_items_with_a_price=0,
		website_warehouse="",
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module.catalog_filters, "frappe") as filters_frappe,
		mock.patch.object(module, "with_subgroups", return_value=["Spare Parts"]),
	):
		frappe.get_cached_doc.return_value = settings
		filters_frappe.parse_json.side_effect = json.loads
		filters_frappe.get_meta.return_value.get_table_fields.return_value = []
		filters_frappe.get_meta.return_value.has_field.return_value = True

		rule = module.read_rule()

	brand = (("Item", "brand", "in", ["Spirit", "Xterra"]),)
	assert rule == Rule((Row((), brand, ()), Row(("Spare Parts",), (), brand)), None)


def test_a_row_whose_groups_are_all_gone_takes_nothing_and_a_row_with_nothing_is_skipped():
	settings = SimpleNamespace(
		rows=[saved_row("Deleted Group"), saved_row()], only_items_with_a_price=0, website_warehouse=""
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "with_subgroups", return_value=[]),
	):
		frappe.get_cached_doc.return_value = settings

		assert module.read_rule() == Rule((Row((module.NO_GROUP,)),), None)


def test_an_item_is_wanted_when_any_row_takes_it():
	machines = Row((), (("Item", "brand", "=", "Spirit"),), ())
	parts = Row(("Spare Parts",), (), (("Item", "brand", "=", "Spirit"),))
	rows_items = {machines: {"M-1"}, parts: {"P-1", "P-2"}}
	rule = Rule((machines, parts), None)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "row_items", side_effect=lambda row: rows_items[row]),
	):
		frappe.get_all.return_value = []

		assert module.wanted_items(rule) == {"M-1", "P-1", "P-2"}


def test_a_row_lists_the_enabled_items_of_its_groups_that_pass_its_item_filter_and_are_parts_of_the_parents():
	row = Row(
		("Spare Parts", "Belts"), (("Item", "brand", "=", "Spirit"),), (("Item", "brand", "=", "Xterra"),)
	)
	with (
		mock.patch.object(module.catalog_filters, "matching_items", return_value={"A", "B", "C"}) as matching,
		mock.patch.object(
			module.catalog_filters, "parts_of_items_matching", return_value={"B", "C", "Z"}
		) as parts,
	):
		assert module.row_items(row) == {"B", "C"}

	assert matching.call_args.args[0] == [
		["Item", "disabled", "=", 0],
		["Item", "brand", "=", "Spirit"],
		["Item", "item_group", "in", ["Spare Parts", "Belts"]],
	]
	parts.assert_called_once_with([["Item", "brand", "=", "Xterra"]])


def test_a_row_with_a_bom_filter_asks_for_no_parts_when_no_item_passes_the_rest():
	row = Row(("Belts",), (), (("Item", "brand", "=", "Xterra"),))
	with (
		mock.patch.object(module.catalog_filters, "matching_items", return_value=set()),
		mock.patch.object(module.catalog_filters, "parts_of_items_matching") as parts,
	):
		assert module.row_items(row) == set()

	parts.assert_not_called()


@pytest.mark.parametrize(
	("row", "group", "item_matches", "is_part", "expected"),
	[
		(Row(("Belts",)), "Belts", True, True, True),
		(Row(("Belts",)), "Motors", True, True, False),
		(Row(()), "Anything", True, True, True),
		(Row((), (("Item", "brand", "=", "Spirit"),)), "Anything", False, True, False),
		(Row(("Belts",), (), (("Item", "brand", "=", "Spirit"),)), "Belts", True, False, False),
		(Row(("Belts",), (), (("Item", "brand", "=", "Spirit"),)), "Belts", True, True, True),
	],
)
def test_one_row_takes_one_item(row, group, item_matches, is_part, expected):
	with (
		mock.patch.object(module.catalog_filters, "item_matches", return_value=item_matches),
		mock.patch.object(module.catalog_filters, "is_part_of_items_matching", return_value=is_part),
	):
		assert module.row_takes(row, group, "ITEM-1") is expected


def price_row(item_code, customer=None, valid_from=None, valid_upto=None):
	return SimpleNamespace(
		item_code=item_code, customer=customer, valid_from=valid_from, valid_upto=valid_upto
	)


def test_a_price_counts_only_for_every_shopper_and_only_while_it_is_valid():
	rows = [
		price_row("OPEN"),
		price_row("ONE-CUSTOMER", customer="ACME"),
		price_row("EXPIRED", valid_from=date(2026, 9, 1), valid_upto=date(2026, 10, 21)),
		price_row("NOT-YET", valid_from=date(2026, 10, 23)),
		price_row("ENDS-TODAY", valid_from=date(2026, 10, 1), valid_upto=date(2026, 10, 22)),
		price_row("STARTS-TODAY", valid_from=date(2026, 10, 22)),
		price_row("BOTH", customer="ACME"),
		price_row("BOTH"),
	]
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "getdate", return_value=date(2026, 10, 22)),
	):
		frappe.get_all.return_value = rows

		assert module.priced_items("Standard Selling") == {"OPEN", "ENDS-TODAY", "STARTS-TODAY", "BOTH"}


def test_one_item_is_wanted_with_the_same_price_test():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "getdate", return_value=date(2026, 10, 22)),
	):
		frappe.db.get_value.return_value = SimpleNamespace(disabled=0, item_group="Belts")
		frappe.get_all.return_value = [price_row("BELT-1", customer="ACME")]

		assert module.is_wanted(RULE, "BELT-1") is False

		frappe.get_all.return_value = [price_row("BELT-1")]

		assert module.is_wanted(RULE, "BELT-1") is True
		assert frappe.get_all.call_args.kwargs["filters"]["item_code"] == "BELT-1"


def test_publish_all_counts_what_it_publishes_and_unpublishes():
	website_items = {
		"B": state("WI-B", False, True),
		"C": state("WI-C", True, False),
		"E": state("WI-E", True, True),
	}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_rule", return_value=RULE),
		mock.patch.object(module, "wanted_items", return_value={"B", "C", "D"}),
		mock.patch.object(module, "website_item_states", side_effect=lambda codes=None: website_items),
		mock.patch.object(module, "apply_action") as apply_action,
	):
		counts = module.publish_all()

	assert counts == Counts(published=2, unpublished=1)
	assert apply_action.call_args_list == [
		mock.call("B", "publish", "WI-B", None),
		mock.call("D", "create", None, None),
		mock.call("E", "unpublish", "WI-E", None),
	]
	frappe.db.commit.assert_not_called()


def test_publish_all_counts_the_website_items_it_gives_a_warehouse():
	website_items = {
		"A": state("WI-A", True, True),
		"B": state("WI-B", False, True),
		"C": WebsiteItemState("WI-C", True, True, "Other"),
	}
	with (
		mock.patch.object(module, "frappe"),
		mock.patch.object(
			module, "read_rule", return_value=RULE._replace(website_warehouse="Spirit Warehouse")
		),
		mock.patch.object(module, "wanted_items", return_value={"A", "B", "C"}),
		mock.patch.object(module, "website_item_states", return_value=website_items),
		mock.patch.object(module, "apply_action"),
	):
		counts = module.publish_all()

	assert counts == Counts(published=1, unpublished=0, warehoused=1)


def test_an_item_that_fails_goes_to_the_error_log_and_the_job_goes_on():
	def apply_action(item_code, action, website_item_name=None, website_warehouse=None):
		if item_code == "B":
			raise ValueError("Already Published")

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_rule", return_value=RULE),
		mock.patch.object(module, "wanted_items", return_value={"A", "B", "C"}),
		mock.patch.object(module, "website_item_states", return_value={}),
		mock.patch.object(module, "apply_action", side_effect=apply_action) as applied,
	):
		counts = module.publish_all()

	assert [call.args[0] for call in applied.call_args_list] == ["A", "B", "C"]
	assert counts == Counts(published=2, unpublished=0, failed=1)
	assert frappe.db.savepoint.call_count == 3
	frappe.db.rollback.assert_called_once_with(save_point="catalog_rule_item")
	frappe.log_error.assert_called_once_with(title="Shop catalog rule failed for B")


@pytest.mark.parametrize(
	("counts", "message", "indicator"),
	[
		(
			Counts(published=2, unpublished=1, warehoused=3),
			"Catalog published. 2 published, 1 unpublished, 3 warehouse set.",
			"green",
		),
		(
			Counts(published=2, unpublished=0, failed=1),
			"Catalog published. 2 published, 0 unpublished, 0 warehouse set. 1 failed, see the Error Log.",
			"orange",
		),
	],
)
def test_the_message_to_the_user_warns_when_items_failed(counts, message, indicator):
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=str),
		mock.patch.object(module, "publish_all", return_value=counts),
	):
		frappe.session.user = "captain@example.com"

		module.publish_and_tell()

	frappe.publish_realtime.assert_called_once_with(
		"msgprint",
		{"message": message, "indicator": indicator, "title": "Publish now"},
		user="captain@example.com",
	)


def test_publish_all_commits_every_hundred_items():
	codes = {f"P{number:03}" for number in range(250)}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_rule", return_value=RULE),
		mock.patch.object(module, "wanted_items", return_value=codes),
		mock.patch.object(module, "website_item_states", return_value={}),
		mock.patch.object(module, "apply_action"),
	):
		counts = module.publish_all()

	assert counts.published == 250
	assert frappe.db.commit.call_count == 2


def test_publish_all_does_nothing_while_the_rule_is_off():
	with (
		mock.patch.object(module, "read_rule", return_value=None),
		mock.patch.object(module, "apply_action") as apply_action,
	):
		assert module.publish_all() == Counts()

	apply_action.assert_not_called()


def price(item_code, price_list):
	return SimpleNamespace(item_code=item_code, price_list=price_list)


@pytest.fixture
def one_item():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "apply_to_items") as apply_to_items,
	):
		frappe.flags = SimpleNamespace(in_install=False, in_migrate=False, in_patch=False)
		frappe.local.message_log = []
		frappe.db.get_single_value.return_value = "Standard Selling"
		yield SimpleNamespace(frappe=frappe, apply_to_items=apply_to_items)


def test_a_price_in_the_shop_price_list_brings_its_item_to_the_rule(one_item):
	doc = SimpleNamespace(**vars(price("BELT-1", "Standard Selling")), get_doc_before_save=lambda: None)

	module.on_price_change(doc)

	one_item.apply_to_items.assert_called_once_with(["BELT-1"])


def test_a_price_in_another_price_list_does_nothing(one_item):
	doc = SimpleNamespace(**vars(price("BELT-1", "Wholesale")), get_doc_before_save=lambda: None)

	module.on_price_change(doc)

	one_item.apply_to_items.assert_not_called()


def test_a_price_moved_out_of_the_shop_price_list_brings_both_items_to_the_rule(one_item):
	doc = SimpleNamespace(
		**vars(price("BELT-2", "Wholesale")),
		get_doc_before_save=lambda: price("BELT-1", "Standard Selling"),
	)

	module.on_price_change(doc)

	one_item.apply_to_items.assert_called_once_with(["BELT-1", "BELT-2"])


def test_a_saved_item_is_brought_to_the_rule_and_keeps_the_modified_time_the_database_holds(one_item):
	one_item.frappe.db.get_value.return_value = "2026-10-22 08:00:01.500000"
	item = SimpleNamespace(name="BELT-1", modified="2026-10-22 08:00:01.000000")

	module.on_item_update(item)

	one_item.apply_to_items.assert_called_once_with(["BELT-1"])
	assert item.modified == "2026-10-22 08:00:01.500000"


def test_nothing_runs_during_a_migrate(one_item):
	one_item.frappe.flags.in_migrate = True

	module.on_item_update(SimpleNamespace(name="BELT-1"))

	one_item.apply_to_items.assert_not_called()


@pytest.mark.parametrize("rule_messages", [[], ["Item has no field custom_species"]])
def test_a_failure_goes_to_the_error_log_and_shows_only_the_messages_of_the_save(one_item, rule_messages):
	one_item.frappe.local.message_log.append("Valuation rate is zero")

	def fail(item_codes):
		one_item.frappe.local.message_log.extend(rule_messages)
		raise ValueError("boom")

	one_item.apply_to_items.side_effect = fail

	module.on_item_update(SimpleNamespace(name="BELT-1"))

	one_item.frappe.db.rollback.assert_called_once_with(save_point="catalog_rule_item")
	one_item.frappe.log_error.assert_called_once()
	assert one_item.frappe.local.message_log == ["Valuation rate is zero"]


def test_publish_now_refuses_while_the_rule_is_off():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=str),
		mock.patch.object(module, "read_rule", return_value=None),
	):
		frappe.throw.side_effect = RuntimeError("thrown")

		with pytest.raises(RuntimeError, match="thrown"):
			module.enqueue_publish_now()

		frappe.enqueue.assert_not_called()
