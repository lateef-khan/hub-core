# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ordering import job as module
from hub_erp.ordering.types.order_part import OrderPart
from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.usage.types.stock_warehouse import StockWarehouse
from hub_erp.usage.types.usage_settings import UsageSettings

TODAY = date(2026, 10, 19)
STOCK = StockWarehouse(name="Stock", company="Acme", lft=1, rgt=6)
USAGE_SETTINGS = UsageSettings(180, 30, 0, True, (), STOCK)


def part(item_code, supplier="Dyaco"):
	return OrderPart(item_code, supplier, "Shelf A", 60, 60, 0, False)


@pytest.fixture
def site():
	"""A site where auto_indent is off, the stock warehouse is set and two Dyaco parts have a Bin each."""
	state = SimpleNamespace(
		parts=[part("P1"), part("P2")], levels={"P1": StockLevels(), "P2": StockLevels(actual=60)}
	)
	group = SimpleNamespace(
		order_every_weeks=1,
		order_weekday="Monday",
		order_start_date="2026-10-19",
		last_order_date=None,
		next_order_date=date(2026, 10, 19),
		save=mock.Mock(),
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "read_usage_settings", return_value=USAGE_SETTINGS),
		mock.patch.object(module, "read_parts", side_effect=lambda *_: state.parts),
		mock.patch.object(module, "read_stock_levels", side_effect=lambda *_: state.levels),
		mock.patch.object(module, "make_draft_orders", return_value=(["MAT-1"], ["PO-1"], 1)) as drafts,
		mock.patch.object(module, "excluded_item_codes", return_value=set()) as exclusions,
		mock.patch.object(module, "validate_supplier_group"),
		mock.patch.object(module, "getdate", side_effect=lambda value: value),
		mock.patch.object(module, "nowdate", return_value=TODAY),
	):
		frappe.db.get_single_value.return_value = 0
		frappe.get_doc.return_value = group
		frappe.throw.side_effect = RuntimeError
		state.frappe, state.drafts, state.group, state.exclusions = frappe, drafts, group, exclusions
		yield state


def test_only_the_parts_that_are_due_go_to_the_material_request(site):
	result = module.make_group_drafts("Dyaco", TODAY)
	lines = site.drafts.call_args.args[2]
	assert [(line.part.item_code, line.quantity) for line in lines] == [("P1", 60)]
	assert (result.parts_ordered, result.purchase_orders) == (1, ("PO-1",))


def test_the_company_rule_sees_the_due_parts_once_and_a_part_it_leaves_out_is_not_ordered(site):
	site.parts.append(part("P3"))
	site.levels["P3"] = StockLevels()
	site.exclusions.return_value = {"P3"}
	module.make_group_drafts("Dyaco", TODAY)
	# P2 has stock and is not due, so the rule is not asked about it.
	assert [p.item_code for p in site.exclusions.call_args.args[0]] == ["P1", "P3"]
	site.exclusions.assert_called_once()
	assert [line.part.item_code for line in site.drafts.call_args.args[2]] == ["P1"]


def test_a_run_whose_due_parts_are_all_left_out_makes_no_request_and_moves_the_dates_without_a_save(site):
	site.exclusions.return_value = {"P1"}
	result = module.make_group_drafts("Dyaco", TODAY)
	site.drafts.assert_not_called()
	site.group.save.assert_not_called()
	assert result.purchase_orders == ()


def test_the_company_rule_is_not_asked_when_nothing_is_due(site):
	site.levels["P1"] = StockLevels(actual=60)
	module.make_group_drafts("Dyaco", TODAY)
	site.exclusions.assert_not_called()


def test_a_company_rule_that_fails_stops_the_run_before_any_draft(site):
	site.exclusions.side_effect = ValueError("broken rule")
	with pytest.raises(ValueError, match="broken rule"):
		module.make_group_drafts("Dyaco", TODAY)
	site.drafts.assert_not_called()
	site.group.save.assert_not_called()


def test_a_part_the_drafts_skipped_is_not_counted_as_ordered(site):
	site.drafts.return_value = (["MAT-1"], ["PO-1"], 0)
	assert module.make_group_drafts("Dyaco", TODAY).parts_ordered == 0


def test_a_part_with_no_bin_is_counted_as_having_nothing(site):
	site.levels.clear()
	module.make_group_drafts("Dyaco", TODAY)
	assert len(site.drafts.call_args.args[2]) == 2


def test_a_run_with_drafts_saves_the_group_so_the_reminder_fires(site):
	module.make_group_drafts("Dyaco", TODAY)
	assert site.group.last_order_date == TODAY
	site.group.save.assert_called_once_with()


def test_a_run_with_nothing_due_makes_no_request_and_moves_the_dates_without_a_save(site):
	site.levels["P1"] = StockLevels(actual=60)
	result = module.make_group_drafts("Dyaco", TODAY)
	site.drafts.assert_not_called()
	site.group.save.assert_not_called()
	assert result.purchase_orders == ()
	assert site.frappe.db.set_value.call_args.args[:3] == (
		"Supplier Group",
		"Dyaco",
		{"last_order_date": TODAY, "next_order_date": site.group.next_order_date},
	)


def test_a_second_run_the_same_day_finds_the_first_request_on_the_way_and_makes_nothing(site):
	module.make_group_drafts("Dyaco", TODAY)
	# The first run's Material Request is now in the Bin's indented quantity.
	site.levels["P1"] = StockLevels(indented=60)
	site.drafts.reset_mock()
	result = module.make_group_drafts("Dyaco", TODAY)
	site.drafts.assert_not_called()
	assert result.purchase_orders == ()


def test_the_run_refuses_while_auto_indent_is_on(site):
	site.frappe.db.get_single_value.return_value = 1
	with pytest.raises(RuntimeError):
		module.make_group_drafts("Dyaco", TODAY)
	assert "Auto Material Request is on" in site.frappe.throw.call_args.args[0]
	site.drafts.assert_not_called()
	site.group.save.assert_not_called()


def test_the_button_refuses_while_auto_indent_is_on(site):
	site.frappe.db.get_single_value.return_value = 1
	with pytest.raises(RuntimeError):
		module.enqueue_make_drafts("Dyaco")
	site.frappe.enqueue.assert_not_called()


def test_the_button_refuses_a_group_the_user_may_not_write(site):
	def has_permission(doctype, ptype, doc=None, throw=False):
		if doc != "Dyaco":
			raise PermissionError

	site.frappe.has_permission.side_effect = has_permission
	with pytest.raises(PermissionError):
		module.enqueue_make_drafts("Others")
	site.frappe.enqueue.assert_not_called()
	module.enqueue_make_drafts("Dyaco")
	site.frappe.enqueue.assert_called_once()


def test_the_run_refuses_with_no_stock_warehouse(site):
	with (
		mock.patch.object(
			module, "read_usage_settings", return_value=UsageSettings(180, 30, 0, True, (), None)
		),
		pytest.raises(RuntimeError),
	):
		module.make_group_drafts("Dyaco", TODAY)
	assert "Stock Warehouse is not set" in site.frappe.throw.call_args.args[0]


def test_the_daily_job_runs_the_groups_whose_order_day_has_come(site):
	site.frappe.get_all.return_value = ["Dyaco", "Others"]
	assert module.make_due_drafts() == 2
	assert site.frappe.get_all.call_args.kwargs["filters"] == [
		["next_order_date", "is", "set"],
		["next_order_date", "<=", TODAY],
	]
	assert site.frappe.db.commit.call_count == 2


def test_the_daily_job_does_nothing_while_auto_indent_is_on_and_says_why(site):
	site.frappe.get_all.return_value = ["Dyaco"]
	site.frappe.db.get_single_value.return_value = 1
	assert module.make_due_drafts() == 0
	site.drafts.assert_not_called()
	assert "Auto Material Request is on" in site.frappe.log_error.call_args.kwargs["message"]


def test_the_daily_job_logs_nothing_when_no_group_is_due_even_while_auto_indent_is_on(site):
	site.frappe.get_all.return_value = []
	site.frappe.db.get_single_value.return_value = 1
	assert module.make_due_drafts() == 0
	site.frappe.log_error.assert_not_called()


def test_a_group_that_fails_is_rolled_back_and_the_next_group_still_runs(site):
	site.frappe.get_all.return_value = ["Broken", "Dyaco"]
	site.drafts.side_effect = [ValueError("no"), (["MAT-2"], ["PO-2"], 1)]
	assert module.make_due_drafts() == 1
	site.frappe.db.rollback.assert_called_once_with()
	assert site.frappe.log_error.call_args.kwargs["title"] == "Draft Purchase Orders for Broken were not made"
