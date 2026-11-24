# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import fold as module


@pytest.fixture
def site():
	"""A site whose guest Customers are set with `guests`; every call that changes something goes to `site.calls`."""
	calls = mock.Mock()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "add_days", return_value="CUTOFF"),
		mock.patch.object(module, "now_datetime"),
		mock.patch.object(module, "guest_customer_group", return_value="Guests") as group,
		mock.patch.object(module, "clear_sessions", calls.clear_sessions),
		mock.patch.object(module, "rename_doc", calls.rename_doc),
	):
		frappe.delete_doc = calls.delete_doc
		frappe.db.savepoint = calls.savepoint
		frappe.db.rollback = calls.rollback
		frappe.db.commit = calls.commit
		frappe.db.delete = calls.delete
		yield SimpleNamespace(frappe=frappe, group=group, calls=calls)


def guests(site, customers, orders=None, shoppers=None):
	"""The guest Customers as (name, email), oldest first. `orders` gives each Customer's orders as "old" (placed
	more than a day ago) or "new"; a Customer left out has none. `shoppers` gives each Customer's shopper Users."""
	orders = orders or {}
	shoppers = shoppers or {}

	def get_all(doctype, **kwargs):
		if doctype == "Customer":
			return [{"name": name, "hub_erp_guest_email": email} for name, email in customers]
		return list(shoppers.get(kwargs["filters"]["parent"], []))

	def exists(doctype, filters):
		placed = orders.get(filters["customer"], [])
		return "SO" if ("new" in placed if "creation" in filters else placed) else None

	site.frappe.get_all.side_effect = get_all
	site.frappe.db.exists.side_effect = exists


def merges(site):
	return [call.args[1:3] for call in site.calls.rename_doc.call_args_list]


def test_a_newer_guest_customer_folds_into_the_oldest_with_the_same_email(site):
	guests(
		site,
		[("CUST-1", "ann@example.com"), ("CUST-2", "ann@example.com"), ("CUST-3", "bob@example.com")],
		orders={"CUST-1": ["old"], "CUST-2": ["old"], "CUST-3": ["old"]},
	)

	assert module.fold_guest_customers() == [("CUST-2", "CUST-1")]

	site.calls.rename_doc.assert_called_once_with(
		"Customer",
		"CUST-2",
		"CUST-1",
		merge=True,
		ignore_permissions=True,
		show_alert=False,
		rebuild_search=False,
	)


def test_only_guest_customers_of_the_guest_customer_group_are_read(site):
	guests(site, [])

	module.fold_guest_customers()

	filters = site.frappe.get_all.call_args.kwargs["filters"]
	assert filters["customer_group"] == "Guests"
	assert filters["disabled"] == 0
	assert filters["default_price_list"] == ["is", "not set"]


def test_with_no_guest_customer_group_nothing_is_folded(site):
	site.group.return_value = None

	assert module.fold_guest_customers() == []

	site.frappe.get_all.assert_not_called()
	site.calls.rename_doc.assert_not_called()


def test_a_guest_customer_with_an_order_from_the_last_day_waits_for_a_later_run(site):
	guests(
		site,
		[("CUST-1", "ann@example.com"), ("CUST-2", "ann@example.com")],
		orders={"CUST-1": ["old"], "CUST-2": ["old", "new"]},
	)

	assert module.fold_guest_customers() == []


def test_nothing_folds_into_a_guest_customer_with_an_order_from_the_last_day(site):
	guests(
		site,
		[("CUST-1", "ann@example.com"), ("CUST-2", "ann@example.com")],
		orders={"CUST-1": ["new"], "CUST-2": ["old"]},
	)

	assert module.fold_guest_customers() == []


def test_a_guest_customer_with_no_order_is_neither_folded_nor_folded_into(site):
	guests(
		site,
		[("CUST-0", "ann@example.com"), ("CUST-1", "ann@example.com"), ("CUST-2", "ann@example.com")],
		orders={"CUST-1": ["old"], "CUST-2": ["old"]},
	)

	module.fold_guest_customers()

	assert merges(site) == [("CUST-2", "CUST-1")]


def test_the_shoppers_are_signed_out_before_the_merge_and_deleted_after_it(site):
	guests(
		site,
		[("CUST-1", "ann@example.com"), ("CUST-2", "ann@example.com")],
		orders={"CUST-1": ["old"], "CUST-2": ["old"]},
		shoppers={"CUST-1": ["one@guest.invalid"], "CUST-2": ["two@guest.invalid"]},
	)

	module.fold_guest_customers()

	steps = [(call[0], call.args[:3]) for call in site.calls.mock_calls]
	assert steps == [
		("clear_sessions", ("two@guest.invalid",)),
		("clear_sessions", ("one@guest.invalid",)),
		("savepoint", (module.SAVEPOINT,)),
		("rename_doc", ("Customer", "CUST-2", "CUST-1")),
		("delete_doc", ("User", "two@guest.invalid")),
		("delete_doc", ("User", "one@guest.invalid")),
		(
			"delete",
			(
				"Portal User",
				{"parenttype": "Customer", "parent": "CUST-1", "user": ["in", ["one@guest.invalid"]]},
			),
		),
		("commit", ()),
	]
	assert all(call.kwargs == {"force": True} for call in site.calls.clear_sessions.call_args_list)


def test_a_fold_that_fails_is_undone_and_logged_and_the_next_fold_still_runs(site):
	guests(
		site,
		[
			("CUST-1", "ann@example.com"),
			("CUST-2", "ann@example.com"),
			("CUST-3", "bob@example.com"),
			("CUST-4", "bob@example.com"),
		],
		orders={name: ["old"] for name in ("CUST-1", "CUST-2", "CUST-3", "CUST-4")},
	)
	site.calls.rename_doc.side_effect = lambda doctype, old, new, **kwargs: (
		(_ for _ in ()).throw(RuntimeError("currency")) if old == "CUST-2" else None
	)

	assert module.fold_guest_customers() == [("CUST-4", "CUST-3")]

	site.calls.rollback.assert_called_once_with(save_point=module.SAVEPOINT)
	site.frappe.log_error.assert_called_once()


def test_a_fold_whose_savepoint_is_gone_is_rolled_back_in_full_and_logged_and_the_next_fold_still_runs(site):
	guests(
		site,
		[
			("CUST-1", "ann@example.com"),
			("CUST-2", "ann@example.com"),
			("CUST-3", "bob@example.com"),
			("CUST-4", "bob@example.com"),
		],
		orders={name: ["old"] for name in ("CUST-1", "CUST-2", "CUST-3", "CUST-4")},
	)
	# A deadlock rolls the whole transaction back, so the savepoint no longer exists.
	site.calls.rename_doc.side_effect = lambda doctype, old, new, **kwargs: (
		(_ for _ in ()).throw(RuntimeError("deadlock")) if old == "CUST-2" else None
	)
	site.calls.rollback.side_effect = lambda **kwargs: (
		(_ for _ in ()).throw(RuntimeError("SAVEPOINT does not exist")) if kwargs else None
	)

	assert module.fold_guest_customers() == [("CUST-4", "CUST-3")]

	site.calls.rollback.assert_called_with()
	site.frappe.log_error.assert_called_once()


def test_a_run_folds_at_most_the_limit(site):
	guests(
		site,
		[(f"CUST-{n}", "ann@example.com") for n in range(4)],
		orders={f"CUST-{n}": ["old"] for n in range(4)},
	)

	assert module.fold_guest_customers(limit=2) == [("CUST-1", "CUST-0"), ("CUST-2", "CUST-0")]


def test_each_fold_is_committed_on_its_own(site):
	guests(
		site,
		[(f"CUST-{n}", "ann@example.com") for n in range(3)],
		orders={f"CUST-{n}": ["old"] for n in range(3)},
	)

	module.fold_guest_customers()

	assert site.calls.commit.call_count == 2
