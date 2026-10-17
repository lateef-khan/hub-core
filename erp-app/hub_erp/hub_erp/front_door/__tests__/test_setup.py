# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.front_door import setup
from hub_erp.shared import company_hooks

SECRET = "s" * 48
ERP = "https://hub.example.com"
HUB = "https://chat.example.com"
DESK = "https://desk.example.com"
# The company's own roles, and ERPNext's Support Team, which the site has already.
OWN_ROLES = ["Hub-Admin", "Hub-Guest", "Hub-Staff"]
SUPPORT_TEAM = "Support Team"
ROLES = sorted([*OWN_ROLES, SUPPORT_TEAM])
# The company app's hooks.py, as `frappe.get_hooks` gives it: each key a list.
HOOKS = {
	"hub_erp_roles": ROLES,
	"hub_erp_client_id": ["acme-hub"],
	"hub_erp_client_name": ["Acme AI"],
}


class FakeDoc:
	"""An existing record: `get` reads the values it holds; `save` and `update` are recorded."""

	def __init__(self, values, allowed_roles=(), password=None):
		self.values = dict(values)
		self.allowed_roles = [SimpleNamespace(role=r) for r in allowed_roles]
		self.password = password
		self.save = mock.Mock()
		self.append = mock.Mock()

	def get(self, field, default=None):
		return self.values.get(field, default)

	def get_password(self, field, raise_exception=True):
		return self.password

	def update(self, values):
		self.values.update(values)
		return self

	def set(self, field, value):
		pass


@pytest.fixture
def site():
	"""A site with only Support Team, and the company app's hooks. `_made` lists the documents
	`frappe.get_doc({...}).insert()` made."""
	hooks = dict(HOOKS)
	with (
		mock.patch.object(setup, "frappe") as frappe,
		mock.patch.object(setup, "update_site_config") as update_site_config,
		mock.patch.object(company_hooks, "frappe") as hook_reader,
	):
		frappe.conf = {}
		frappe.db.exists.side_effect = lambda doctype, name=None: doctype == "Role" and name == SUPPORT_TEAM
		hook_reader.get_hooks.side_effect = lambda key: hooks.get(key, [])
		yield SimpleNamespace(frappe=frappe, config=update_site_config, hooks=hooks)


def _made(site) -> list[dict]:
	return [call.args[0] for call in site.frappe.get_doc.call_args_list if isinstance(call.args[0], dict)]


def test_the_stage_without_hub_url_makes_the_roles_the_issuer_and_host_name_and_no_client(site):
	setup.apply(ERP, SECRET)

	made = _made(site)
	assert [d["role_name"] for d in made if d["doctype"] == "Role"] == OWN_ROLES
	assert [d["doctype"] for d in made if d["doctype"] not in ("Role",)] == ["Social Login Key"]
	issuer = next(d for d in made if d["doctype"] == "Social Login Key")
	assert (issuer["base_url"], issuer["custom_base_url"], issuer["enable_social_login"]) == (ERP, 1, 0)
	assert [call.args for call in site.config.call_args_list] == [("host_name", ERP)]
	site.frappe.db.commit.assert_called_once_with()


def test_the_roles_are_made_with_desk_access_and_support_team_that_exists_is_not_made(site):
	setup.apply(ERP, SECRET)

	role_docs = [d for d in _made(site) if d["doctype"] == "Role"]
	assert all(d["desk_access"] == 1 for d in role_docs)
	assert SUPPORT_TEAM not in {d["role_name"] for d in role_docs}


def test_a_role_that_exists_is_not_made_again(site):
	site.frappe.db.exists.side_effect = lambda doctype, name=None: (
		doctype == "Role" and name in (SUPPORT_TEAM, "Hub-Staff")
	)
	setup.apply(ERP, SECRET)

	assert "Hub-Staff" not in {d["role_name"] for d in _made(site) if d["doctype"] == "Role"}


def test_the_roles_of_every_app_are_made_each_once(site):
	site.hooks["hub_erp_roles"] = [*ROLES, "Hub-Dealer", "Hub-Staff"]
	setup.apply(ERP, SECRET)

	assert [d["role_name"] for d in _made(site) if d["doctype"] == "Role"] == [
		"Hub-Admin",
		"Hub-Dealer",
		"Hub-Guest",
		"Hub-Staff",
	]


@pytest.mark.parametrize(
	("missing", "hub_url"),
	[("hub_erp_roles", None), ("hub_erp_client_id", HUB), ("hub_erp_client_name", HUB)],
)
def test_a_hook_the_company_app_does_not_set_stops_before_anything_changes(site, missing, hub_url, capsys):
	del site.hooks[missing]
	with pytest.raises(SystemExit) as exit_:
		setup.apply(ERP, SECRET, hub_url=hub_url)

	assert exit_.value.code == 1
	assert f"Set {missing} in the company app's hooks.py." in capsys.readouterr().err
	assert _made(site) == []
	site.config.assert_not_called()
	site.frappe.db.commit.assert_not_called()


def test_the_stage_without_hub_url_needs_no_client_hooks(site):
	del site.hooks["hub_erp_client_id"]
	del site.hooks["hub_erp_client_name"]
	setup.apply(ERP, SECRET)

	site.frappe.db.commit.assert_called_once_with()


def test_the_stage_with_hub_url_also_makes_the_client_and_writes_the_two_keys(site):
	setup.apply(ERP, SECRET, hub_url=HUB, desk_url=DESK)

	client = next(d for d in _made(site) if d["doctype"] == "OAuth Client")
	assert client["app_name"] == "Acme AI"
	insert = next(c for c in site.frappe.get_doc.return_value.insert.call_args_list if "set_name" in c.kwargs)
	assert insert.kwargs["set_name"] == "acme-hub"
	assert client["client_secret"] == SECRET
	assert client["redirect_uris"] == f"{HUB}/signin-erp"
	assert client["skip_authorization"] == 1
	assert [row["role"] for row in client["allowed_roles"]] == ROLES
	assert dict(call.args for call in site.config.call_args_list) == {
		"host_name": ERP,
		"hub_url": HUB,
		"desk_url": DESK,
	}


def test_hub_url_without_desk_url_writes_no_desk_url(site):
	setup.apply(ERP, SECRET, hub_url=HUB)

	assert "desk_url" not in dict(call.args for call in site.config.call_args_list)


def test_desk_url_without_hub_url_is_not_written(site):
	setup.apply(ERP, SECRET, desk_url=DESK)

	assert [call.args[0] for call in site.config.call_args_list] == ["host_name"]


def test_trailing_slashes_are_dropped_from_every_url(site):
	setup.apply(ERP + "/", SECRET, hub_url=HUB + "/", desk_url=DESK + "/")

	assert dict(call.args for call in site.config.call_args_list) == {
		"host_name": ERP,
		"hub_url": HUB,
		"desk_url": DESK,
	}


def test_a_key_that_already_holds_its_value_is_not_written_again(site):
	site.frappe.conf = {"host_name": ERP, "hub_url": HUB, "desk_url": DESK}
	setup.apply(ERP, SECRET, hub_url=HUB, desk_url=DESK)

	site.config.assert_not_called()


@pytest.mark.parametrize("secret", ["", "s" * 31])
def test_a_secret_under_32_characters_is_refused_before_anything_changes(site, secret, capsys):
	with pytest.raises(SystemExit) as exit_:
		setup.apply(ERP, secret, hub_url=HUB)

	assert exit_.value.code == 1
	assert "at least 32 characters" in capsys.readouterr().err
	assert _made(site) == []
	site.config.assert_not_called()
	site.frappe.db.commit.assert_not_called()


@pytest.mark.parametrize(
	"erp_url", ["hub.example.com", "https://hub.example.com/desk", "ftp://hub.example.com", ""]
)
def test_an_erp_url_that_is_not_one_origin_is_refused(site, erp_url, capsys):
	with pytest.raises(SystemExit):
		setup.apply(erp_url, SECRET)

	assert "erp_url must be one origin" in capsys.readouterr().err
	assert _made(site) == []


def test_an_issuer_that_has_every_value_is_not_saved(site):
	wanted = {
		"social_login_provider": "Frappe",
		"provider_name": "Frappe",
		"enable_social_login": 0,
		"custom_base_url": 1,
		"base_url": ERP,
		"authorize_url": "/api/method/frappe.integrations.oauth2.authorize",
		"access_token_url": "/api/method/frappe.integrations.oauth2.get_token",
		"redirect_url": "/api/method/frappe.integrations.oauth2_logins.login_via_frappe",
		"api_endpoint": "/api/method/frappe.integrations.oauth2.openid_profile",
	}
	key = FakeDoc(wanted)
	site.frappe.db.exists.side_effect = lambda doctype, name=None: True
	site.frappe.get_doc.return_value = key

	assert setup._ensure_issuer(ERP) is False
	key.save.assert_not_called()


def test_an_issuer_on_the_old_address_is_saved_with_the_new_one(site):
	key = FakeDoc({"base_url": "https://erp.example.com"})
	site.frappe.db.exists.side_effect = lambda doctype, name=None: True
	site.frappe.get_doc.return_value = key

	assert setup._ensure_issuer(ERP) is True
	assert key.values["base_url"] == ERP
	key.save.assert_called_once()


def _client() -> FakeDoc:
	values = {
		"app_name": "Acme AI",
		"skip_authorization": 1,
		"scopes": "openid email profile",
		"redirect_uris": f"{HUB}/signin-erp",
		"default_redirect_uri": f"{HUB}/signin-erp",
		"grant_type": "Authorization Code",
		"response_type": "Code",
		"token_endpoint_auth_method": "Client Secret Post",
	}
	return FakeDoc(values, allowed_roles=ROLES, password=SECRET)


def test_a_client_that_has_every_value_is_not_saved(site):
	client = _client()
	site.frappe.db.exists.side_effect = lambda doctype, name=None: True
	site.frappe.get_doc.return_value = client

	assert setup._ensure_client("acme-hub", "Acme AI", ROLES, HUB, SECRET) is False
	client.save.assert_not_called()


def test_a_client_with_another_secret_is_saved_with_the_new_one(site):
	client = _client()
	client.password = "o" * 48
	site.frappe.db.exists.side_effect = lambda doctype, name=None: True
	site.frappe.get_doc.return_value = client

	assert setup._ensure_client("acme-hub", "Acme AI", ROLES, HUB, SECRET) is True
	assert client.values["client_secret"] == SECRET
	client.save.assert_called_once()


def test_a_client_missing_a_role_is_saved_with_all_of_them(site):
	client = _client()
	client.allowed_roles = client.allowed_roles[:-1]
	site.frappe.db.exists.side_effect = lambda doctype, name=None: True
	site.frappe.get_doc.return_value = client

	assert setup._ensure_client("acme-hub", "Acme AI", ROLES, HUB, SECRET) is True
	assert [call.args[1]["role"] for call in client.append.call_args_list] == ROLES
