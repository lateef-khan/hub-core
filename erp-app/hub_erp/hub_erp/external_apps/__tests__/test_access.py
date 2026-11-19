# License: MIT

from hub_erp.external_apps.access import is_allowed
from hub_erp.external_apps.types.external_app import ExternalApp

APP = ExternalApp(app_id="desk", title="Desk", url="{hub_url}/x", roles=("Support Team",))
OPEN_TO_NOBODY = ExternalApp(app_id="x", title="X", url="{hub_url}/x", roles=())


def test_a_user_with_one_of_the_roles_is_allowed():
	assert is_allowed(APP, "agent@example.com", ["Desk User", "Support Team"])


def test_a_user_with_none_of_the_roles_is_refused():
	assert not is_allowed(APP, "sales@example.com", ["Sales User"])


def test_administrator_is_allowed_with_no_role():
	assert is_allowed(APP, "Administrator", [])


def test_an_app_with_no_roles_is_for_administrator_only():
	assert not is_allowed(OPEN_TO_NOBODY, "agent@example.com", ["Support Team"])
	assert is_allowed(OPEN_TO_NOBODY, "Administrator", [])
