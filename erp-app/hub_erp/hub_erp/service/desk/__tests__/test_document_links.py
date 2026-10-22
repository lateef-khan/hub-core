# License: MIT

from unittest import mock

import pytest

from hub_erp.service.desk import document_links as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "add_links") as add_links,
	):
		frappe.db.exists.return_value = False
		yield mock.Mock(frappe=frappe, add_links=add_links)


def test_a_site_with_no_links_gets_all_of_them_on_customer_and_serial_no(site):
	added = module.apply_document_links()

	assert added[:4] == [
		"Customer: Serial No",
		"Customer: RMA",
		"Customer: Task",
		"Customer: Warranty Coverage",
	]
	assert [call.args[0] for call in site.add_links.call_args_list] == ["Customer", "Serial No"]
	assert len(added) == 9


def test_a_second_run_adds_nothing(site):
	site.frappe.db.exists.return_value = True

	assert module.apply_document_links() == []
	site.add_links.assert_not_called()


def test_only_the_missing_link_is_added(site):
	site.frappe.db.exists.side_effect = lambda _, filters: (
		filters["link_doctype"] != "Task" or (filters["parent"] != "Customer")
	)

	assert module.apply_document_links() == ["Customer: Task"]


def test_the_units_of_a_return_are_reached_through_the_table_of_the_return():
	link = module.Connection("RMA Item", "serial_no", parent_doctype="RMA", table_fieldname="items")

	assert module.row(link) == {
		"link_doctype": "RMA Item",
		"link_fieldname": "serial_no",
		"is_child_table": 1,
		"parent_doctype": "RMA",
		"table_fieldname": "items",
	}
