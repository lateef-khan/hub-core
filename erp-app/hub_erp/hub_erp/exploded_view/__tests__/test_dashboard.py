# License: MIT

from hub_erp.exploded_view import dashboard


def test_the_item_form_lists_the_exploded_views_found_by_their_item_field():
	data = {
		"transactions": [{"label": "Groups", "items": ["BOM"]}],
		"non_standard_fieldnames": {"BOM": "item"},
	}
	found = dashboard.extend_item_dashboard(data)
	assert found["non_standard_fieldnames"] == {"BOM": "item", "Exploded View": "item"}
	assert found["transactions"][-1]["items"] == ["Exploded View"]
	assert found["transactions"][0] == {"label": "Groups", "items": ["BOM"]}


def test_an_item_dashboard_with_no_groups_gets_one():
	found = dashboard.extend_item_dashboard({})
	assert found["transactions"][0]["items"] == ["Exploded View"]
	assert found["non_standard_fieldnames"] == {"Exploded View": "item"}
