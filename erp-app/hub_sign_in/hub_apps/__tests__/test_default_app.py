# License: MIT

import pytest

from hub_sign_in.hub_apps.default_app import default_app

APPS = {"erp": "/desk", "crm": "/crm"}


@pytest.mark.parametrize(
	("value", "expected"),
	[("crm", "crm"), ("erp", "erp"), (None, "erp"), ("", "erp"), ("helpdesk", "erp"), (3, "erp")],
)
def test_hub_default_app_is_a_listed_app_else_erp(value, expected):
	assert default_app(value, APPS) == expected
