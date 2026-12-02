# License: MIT
"""The seam is `forgotten`: the Data fields of a site and the list of state boxes in, the boxes nobody listed out. The fields
are real ones: the framework's and the ERP's own state-like Data fields (Address, Token Cache, Workflow Action, Tax Rule, Warehouse),
plus custom fields a company could add."""

from hub_erp.state_list.scan import forgotten

LISTED = {
	"Address": {"state": "country"},
	"Tax Rule": {"billing_state": "billing_country", "shipping_state": "shipping_country"},
	"Warehouse": {"state": "System Settings"},
}


def test_a_state_like_box_that_is_not_listed_is_reported():
	data_fields = [
		("Address", "state"),
		("Address", "city"),
		("Tax Rule", "billing_state"),
		("Tax Rule", "shipping_state"),
		("Warehouse", "state"),
		("Customer", "custom_province"),
		("Territory", "region"),
		("Item", "statement"),
		("Item", "real_estate"),
	]

	assert forgotten(data_fields, LISTED) == [("Customer", "custom_province"), ("Territory", "region")]


def test_a_field_named_like_a_state_that_is_not_a_place_is_skipped():
	data_fields = [("Token Cache", "state"), ("Workflow Action", "workflow_state")]

	assert forgotten(data_fields, LISTED) == []
