# License: MIT
"""The redirect rules come from the Desk's glue (desk-image/initializers/hub_glue.rb) and the Hub's
sign-in page: a signed-out GET of the sign-in page goes to the Hub with `?app=<id>`; `?local=1` keeps
the site's own form; an unset or non-absolute setting changes nothing.

For `/crm`: Frappe CRM v1.87.0 answers a guest on `/crm` with Frappe's "not permitted" page (its
`www/crm.py` throws PermissionError), and its SPA sends a signed-out user to `/login?redirect-to=/crm`.
Both must end at the Hub with `app=crm`.
"""

import pytest

from hub_sign_in.signed_out_redirect.hub_app_for_request import app_for_path, hub_app_for_request

APPS = {"erp": "/desk", "crm": "/crm"}


def ask(path, *, method="GET", user="Guest", local=None, redirect_to=None, apps=APPS, default="erp"):
	return hub_app_for_request(method, path, user, local, redirect_to, apps, default)


@pytest.mark.parametrize("path", ["/login", "/login/", "//login", "///login//"])
def test_a_signed_out_get_of_the_sign_in_page_is_for_the_default_app(path):
	assert ask(path) == "erp"


def test_the_default_app_can_be_another_listed_app():
	assert ask("/login", default="crm") == "crm"


@pytest.mark.parametrize(
	("redirect_to", "app"),
	[
		("/crm", "crm"),
		("/crm/", "crm"),
		("/crm/leads/view/list", "crm"),
		("/desk", "erp"),
		("/desk/user", "erp"),
		("/crm?x=1", "crm"),
		("/app/home", "erp"),
		("/crm-form/contact", "erp"),
		("//evil.example.com/crm", "erp"),
		("https://evil.example.com/crm", "erp"),
		("", "erp"),
	],
)
def test_the_sign_in_page_is_for_the_app_redirect_to_points_into(redirect_to, app):
	assert ask("/login", redirect_to=redirect_to, default="erp") == app


def test_redirect_to_wins_over_the_default_app():
	assert ask("/login", redirect_to="/crm", default="erp") == "crm"
	assert ask("/login", redirect_to="/desk", default="crm") == "erp"


@pytest.mark.parametrize("path", ["/crm", "/crm/", "/crm/leads", "/crm/deals/view/kanban", "//crm"])
def test_a_signed_out_get_of_the_crm_goes_to_the_hub_as_the_crm(path):
	assert ask(path) == "crm"


@pytest.mark.parametrize("path", ["/desk", "/desk/user"])
def test_a_signed_out_get_of_the_desk_goes_to_the_hub_as_the_erp(path):
	assert ask(path) == "erp"


def test_a_site_that_does_not_list_the_crm_leaves_its_page_alone():
	assert ask("/crm", apps={"erp": "/desk"}) is None
	assert ask("/login", redirect_to="/crm", apps={"erp": "/desk"}) == "erp"


@pytest.mark.parametrize(
	("method", "path", "user", "local"),
	[
		("GET", "/login", "Guest", "1"),
		("GET", "/login", "ann@example.com", None),
		("GET", "/login", "Administrator", None),
		("GET", "/crm", "ann@example.com", None),
		("GET", "/crm", "Administrator", None),
		("POST", "/login", "Guest", None),
		("HEAD", "/login", "Guest", None),
		("POST", "/crm", "Guest", None),
		("GET", "/login-help", "Guest", None),
		("GET", "/crmx", "Guest", None),
		("GET", "/crm-form/contact", "Guest", None),
		("GET", "/api/method/login", "Guest", None),
		("GET", "/api/method/crm.api.session.get_users", "Guest", None),
		("GET", "/hub/sign-out", "Guest", None),
		("GET", "/", "Guest", None),
	],
)
def test_anything_else_stays_on_the_site(method, path, user, local):
	assert ask(path, method=method, user=user, local=local) is None


def test_the_deepest_listed_path_wins():
	apps = {"erp": "/desk", "reports": "/desk/reports"}

	assert app_for_path("/desk/reports/sales", apps) == "reports"
	assert app_for_path("/desk/user", apps) == "erp"
