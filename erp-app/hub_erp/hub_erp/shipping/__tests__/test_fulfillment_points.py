# License: MIT
"""Which fulfillment point each line of a Sales Order gets. The order of the rules comes from the fulfillment model
design (data/hubcore-fulfillment-model-design, section 3.4), per line as the captain chose: the line's own point, then
the order's default point, then the proposal (the Shipping Rule's point, else the site's default point), which the
company hook may replace."""

from unittest import mock

import pytest

from hub_erp.shipping import fulfillment_points as module


class Row(dict):
	__getattr__ = dict.get

	def __setattr__(self, key, value):
		self[key] = value


class Refused(Exception):
	"""Stands in for frappe.ValidationError."""


def sales_order(*points, default=None, before=None, shipping_rule=None, docstatus=0):
	order = mock.Mock()
	order.docstatus = docstatus
	order.items = [Row(name=f"line-{idx}", fulfillment_point=point) for idx, point in enumerate(points, 1)]
	fields = {"items": order.items, "set_fulfillment_point": default, "shipping_rule": shipping_rule}
	order.get.side_effect = lambda field, fallback=None: fields.get(field, fallback)
	order.get_doc_before_save.return_value = before
	return order


@pytest.fixture
def site():
	"""Four points: "Ship queue" (the default), "Partner ships" (a partner), "Counter" (a pickup) and "Old dock"
	(disabled). Two Shipping Rules: "Store pickup" names the counter, "Ground" names no point."""
	points = {
		"Ship queue": Row(fulfillment_type="Ship", disabled=0, is_default=1),
		"Partner ships": Row(fulfillment_type="Partner", disabled=0, is_default=0),
		"Counter": Row(fulfillment_type="Pickup", disabled=0, is_default=0),
		"Old dock": Row(fulfillment_type="Ship", disabled=1, is_default=0),
	}
	state = {
		"points": points,
		"hooks": [],
		"rules": {"Store pickup": "Counter", "Ground": None, "Dock pickup": "Old dock"},
	}

	def get_value(doctype, name, fields=None, **kwargs):
		if doctype == "Shipping Rule":
			return state["rules"].get(name)

		if isinstance(name, dict):
			return next(
				(key for key, point in state["points"].items() if point.is_default and not point.disabled),
				None,
			)
		return state["points"].get(name)

	def throw(message, *args, **kwargs):
		raise Refused(message)

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "hook_functions", side_effect=lambda key: state["hooks"]),
	):
		frappe.db.get_value.side_effect = get_value
		frappe.throw.side_effect = throw
		yield state


def points_of(order):
	return [row.fulfillment_point for row in order.items]


def test_a_line_with_its_own_point_keeps_it_and_the_hook_is_not_asked(site):
	hook = mock.Mock(return_value="Ship queue")
	site["hooks"] = [hook]
	order = sales_order("Partner ships")
	module.set_points(order)
	assert points_of(order) == ["Partner ships"]
	hook.assert_not_called()


def test_the_orders_default_point_fills_the_lines_that_have_none(site):
	hook = mock.Mock(return_value="Ship queue")
	site["hooks"] = [hook]
	order = sales_order(None, "Ship queue", "", default="Partner ships")
	module.set_points(order)
	assert points_of(order) == ["Partner ships", "Ship queue", "Partner ships"]
	hook.assert_not_called()


def test_with_no_hook_a_line_gets_the_default_point(site):
	order = sales_order(None, None)
	module.set_points(order)
	assert points_of(order) == ["Ship queue", "Ship queue"]


def test_the_company_hook_may_choose_a_point_for_each_line(site):
	# The hook gets the order, the line and the default point, and sends line 2 to the partner.
	site["hooks"] = [lambda order, line, proposed: "Partner ships" if line.name == "line-2" else None]
	order = sales_order(None, None)
	module.set_points(order)
	assert points_of(order) == ["Ship queue", "Partner ships"]


def test_the_first_hook_that_names_a_point_wins(site):
	second = mock.Mock(return_value="Ship queue")
	site["hooks"] = [
		lambda order, line, proposed: None,
		lambda order, line, proposed: "Partner ships",
		second,
	]
	order = sales_order(None)
	module.set_points(order)
	assert points_of(order) == ["Partner ships"]
	second.assert_not_called()


# Step 2 of the design's determination (section 3.4), per line: after the line's own point and the order's default, the
# Shipping Rule's point is the proposal for a line that has none, in place of the default point.
def test_the_shipping_rules_point_is_the_proposal_for_a_line_with_no_point(site):
	order = sales_order(None, "Partner ships", shipping_rule="Store pickup")
	module.set_points(order)
	assert points_of(order) == ["Counter", "Partner ships"]


def test_a_shipping_rule_with_no_point_leaves_the_default_point(site):
	order = sales_order(None, shipping_rule="Ground")
	module.set_points(order)
	assert points_of(order) == ["Ship queue"]


def test_the_orders_default_point_comes_before_the_shipping_rules_point(site):
	order = sales_order(None, default="Partner ships", shipping_rule="Store pickup")
	module.set_points(order)
	assert points_of(order) == ["Partner ships"]


def test_the_hook_may_replace_the_shipping_rules_point_and_is_told_it(site):
	hook = mock.Mock(return_value="Partner ships")
	site["hooks"] = [hook]
	order = sales_order(None, shipping_rule="Store pickup")
	module.set_points(order)
	assert hook.call_args.args[2] == "Counter"
	assert points_of(order) == ["Partner ships"]


def test_a_shipping_rule_whose_point_is_disabled_proposes_the_default_point(site):
	order = sales_order(None, shipping_rule="Dock pickup")
	module.set_points(order)
	assert points_of(order) == ["Ship queue"]


# The captain's decision on a draft whose Shipping Rule changes: the lines that still hold the old proposal move to the
# new one, as a new Set Fulfillment Point moves them; a line a person set elsewhere stays; a submitted order is kept.
def test_a_draft_saved_then_given_the_pickup_rule_moves_its_lines_to_the_pickup_point(site):
	before = sales_order("Ship queue", "Ship queue")
	order = sales_order("Ship queue", "Ship queue", before=before, shipping_rule="Store pickup")
	module.set_points(order)
	assert points_of(order) == ["Counter", "Counter"]


def test_a_rule_change_leaves_a_line_a_person_set_to_another_point(site):
	before = sales_order("Ship queue", "Partner ships")
	order = sales_order("Ship queue", "Partner ships", before=before, shipping_rule="Store pickup")
	module.set_points(order)
	assert points_of(order) == ["Counter", "Partner ships"]


def test_a_rule_change_from_one_method_to_another_moves_the_old_rules_lines(site):
	before = sales_order("Counter", shipping_rule="Store pickup")
	order = sales_order("Counter", before=before, shipping_rule="Ground")
	module.set_points(order)
	assert points_of(order) == ["Ship queue"]


def test_a_rule_change_on_a_submitted_order_moves_no_line(site):
	before = sales_order("Ship queue", docstatus=1)
	order = sales_order("Ship queue", before=before, shipping_rule="Store pickup", docstatus=1)
	module.set_points(order)
	assert points_of(order) == ["Ship queue"]


def test_the_hook_is_told_the_default_point(site):
	hook = mock.Mock(return_value=None)
	site["hooks"] = [hook]
	order = sales_order(None)
	module.set_points(order)
	assert hook.call_args.args[1:] == (order.items[0], "Ship queue")


def test_a_site_with_no_default_point_leaves_the_line_with_none(site):
	site["points"]["Ship queue"].is_default = 0
	order = sales_order(None)
	module.set_points(order)
	assert points_of(order) == [""]


def test_a_new_line_on_a_disabled_point_is_refused(site):
	order = sales_order("Old dock")
	with pytest.raises(Refused, match="Old dock"):
		module.set_points(order)


def test_an_old_line_keeps_its_disabled_point(site):
	before = sales_order("Old dock")
	order = sales_order("Old dock", before=before)
	module.set_points(order)
	assert points_of(order) == ["Old dock"]


def test_a_point_that_does_not_exist_is_refused(site):
	site["hooks"] = [lambda order, line, proposed: "No such point"]
	order = sales_order(None)
	with pytest.raises(Refused, match="No such point"):
		module.set_points(order)


@pytest.mark.parametrize(
	("point", "kind"),
	[("Partner ships", "Partner"), ("Counter", "Pickup"), ("Ship queue", "Ship"), ("", "Ship")],
)
def test_a_line_with_no_point_is_shipped_by_us(site, point, kind):
	assert module.point_type(point) == kind


def test_a_point_that_changes_type_works_out_its_open_orders_again_in_one_job():
	with mock.patch.object(module, "frappe") as frappe:
		module.on_type_change("Partner ships", "Ship", "Partner")

	frappe.enqueue.assert_called_once_with(
		"hub_erp.shipping.orders.refresh_point_orders",
		point="Partner ships",
		queue="long",
		job_id="hub_erp_refresh_point_orders::Partner ships",
		deduplicate=True,
		enqueue_after_commit=True,
	)


@pytest.mark.parametrize(("old_type", "new_type"), [(None, "Ship"), ("Ship", "Ship")])
def test_a_new_point_or_a_point_saved_with_the_same_type_starts_no_job(old_type, new_type):
	with mock.patch.object(module, "frappe") as frappe:
		module.on_type_change("Partner ships", old_type, new_type)

	frappe.enqueue.assert_not_called()
