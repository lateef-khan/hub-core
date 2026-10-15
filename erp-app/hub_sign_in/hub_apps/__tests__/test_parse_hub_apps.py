# License: MIT

import pytest

from hub_sign_in.hub_apps.parse_hub_apps import parse_hub_apps


@pytest.mark.parametrize(
	("value", "expected"),
	[
		(None, {"erp": "/desk"}),
		('{"erp": "/desk", "crm": "/crm"}', {"erp": "/desk", "crm": "/crm"}),
		({"erp": "/desk", "crm": "/crm"}, {"erp": "/desk", "crm": "/crm"}),
		({}, {}),
		("", {}),
		("not json", {}),
		("[1]", {}),
		(42, {}),
		({"erp": "/desk", "CRM": "/crm"}, {"erp": "/desk"}),
		({"erp": "/desk", "crm": "crm"}, {"erp": "/desk"}),
		({"erp": "/desk", "crm": "//evil.example.com"}, {"erp": "/desk"}),
		({"erp": "/desk", "crm": "https://evil.example.com"}, {"erp": "/desk"}),
		({"erp": "/desk", "crm": "/crm?x=1"}, {"erp": "/desk"}),
		({"erp": "/desk", "crm": "/"}, {"erp": "/desk"}),
		({"erp": "/desk", "crm": 7}, {"erp": "/desk"}),
		({"erp": "/desk", "": "/crm"}, {"erp": "/desk"}),
	],
)
def test_hub_apps_is_read_from_site_config(value, expected):
	assert parse_hub_apps(value) == expected
