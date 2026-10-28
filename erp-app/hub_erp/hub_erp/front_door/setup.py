# License: MIT
"""Makes the ERP the front door: the Hub's roles, a UUID Person id for every user, the issuer URL and
the site URL, and, once the Hub is live, its OAuth client and its address. Run again at any time;
each step leaves a record that already holds its value.

    bench --site erp execute hub_erp.front_door.setup.apply --kwargs \
        '{"erp_url": "https://erp.example.com", "client_secret": "..."}'

`erp_url` must be the host ERPNext is served on now. When ERPNext moves to another host, run `apply`
again with the new one, so the issuer and `host_name` follow.

Two stages: with only `erp_url` and `client_secret` it prepares the ERP and nothing points at the Hub
yet; with `hub_url` (and `desk_url`) it also writes the OAuth client and the two site config keys the
front end reads. The OAuth client's secret is the Hub's `Auth__Erp__ClientSecret`.

Independent of `hub_url`: with `open_webui_url` and `open_webui_client_secret` it writes the OAuth Client
`open-webui`, and with `desk_program_url` and `desk_client_secret` the OAuth Client `desk`. Staff sign in
to those programs with ERPNext, and no Allow page asks them first.

The company app's `hooks.py` names the roles (`hub_erp_roles`) and the OAuth client
(`hub_erp_client_id`, `hub_erp_client_name`). See the README.
"""

import re
import sys

import frappe
from frappe.installer import update_site_config

from hub_erp.front_door.person_id import give_every_user_a_person_id
from hub_erp.shared.company_hooks import hook_list, hook_value
from hub_erp.shared.entry_point import entry_point
from hub_erp.shared.types.setup_error import SetupError

MIN_SECRET_LENGTH = 32
OPEN_WEBUI_CLIENT_ID = "open-webui"
DESK_CLIENT_ID = "desk"
_ORIGIN = re.compile(r"https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?")


@entry_point
def apply(
	erp_url: str,
	client_secret: str,
	hub_url: str | None = None,
	desk_url: str | None = None,
	open_webui_url: str | None = None,
	open_webui_client_secret: str | None = None,
	desk_client_secret: str | None = None,
	desk_program_url: str | None = None,
) -> None:
	"""`erp_url` is the ERP's public origin: the issuer of the ID tokens, and the site's `host_name`.

	`hub_url` is the Hub's origin and `desk_url` Chatwoot's. They are written, with the OAuth client,
	only when `hub_url` is given.

	`open_webui_url` is Open WebUI's origin. With it, `open_webui_client_secret` is needed.
	`desk_program_url` is the desk program's public origin, the one it sends its sign-in back to (not
	Chatwoot's `desk_url`). With it, `desk_client_secret` is needed, and the `desk` OAuth Client is made.
	"""
	for name, secret in (
		("client_secret", client_secret),
		("open_webui_client_secret", open_webui_client_secret),
		("desk_client_secret", desk_client_secret),
	):
		if secret is not None and len(secret) < MIN_SECRET_LENGTH:
			# The server checks the ID token's HS256 signature with this secret; HS256 needs a key of at least 256 bits.
			raise SetupError(f"{name} must be at least {MIN_SECRET_LENGTH} characters.")
	if open_webui_url and not open_webui_client_secret:
		raise SetupError("open_webui_url needs open_webui_client_secret.")
	if desk_program_url and not desk_client_secret:
		raise SetupError("desk_program_url needs desk_client_secret.")
	erp_url = _origin("erp_url", erp_url)
	hub_url = _origin("hub_url", hub_url) if hub_url else None
	desk_url = _origin("desk_url", desk_url) if desk_url else None
	open_webui_url = _origin("open_webui_url", open_webui_url) if open_webui_url else None
	desk_program_url = _origin("desk_program_url", desk_program_url) if desk_program_url else None
	# Read every hook value before the first change, so a missing one costs nothing.
	roles = hook_list("hub_erp_roles")
	client = (hook_value("hub_erp_client_id"), hook_value("hub_erp_client_name")) if hub_url else None

	_say(f"Roles: made {_names(ensure_roles(roles))}.")
	_say(f"Person ids: gave a UUID to {_names(give_every_user_a_person_id())}.")
	_say(
		f"Issuer: Social Login Key frappe at {erp_url}; {'saved' if _ensure_issuer(erp_url) else 'already set'}."
	)
	written = _write_site_config({"host_name": erp_url})
	if client:
		client_id, client_name = client
		client_saved = _ensure_client(client_id, client_name, roles, hub_url, client_secret)
		_say(f"OAuth Client {client_id}: {'saved' if client_saved else 'already set'}.")
		written += _write_site_config(
			{"hub_url": hub_url, "desk_url": desk_url} if desk_url else {"hub_url": hub_url}
		)
	else:
		_say("No hub_url: the OAuth Client and the front end's keys are left as they are.")
	if open_webui_url:
		saved = _ensure_program_client(
			OPEN_WEBUI_CLIENT_ID,
			"Open WebUI",
			f"{open_webui_url}/oauth/oidc/callback",
			roles,
			open_webui_client_secret,
		)
		_say(f"OAuth Client {OPEN_WEBUI_CLIENT_ID}: {'saved' if saved else 'already set'}.")
	if desk_program_url:
		saved = _ensure_program_client(
			DESK_CLIENT_ID, "Desk", f"{desk_program_url}/desk/callback", roles, desk_client_secret
		)
		_say(f"OAuth Client {DESK_CLIENT_ID}: {'saved' if saved else 'already set'}.")
	_say(f"Site config: wrote {_names(written)}.")
	frappe.db.commit()


def ensure_roles(roles: list[str]) -> list[str]:
	"""Makes each of `roles` that the site lacks. A role that is there, such as ERPNext's own Support
	Team, is left as it is. Returns the roles it made."""
	made = []
	for name in roles:
		if not frappe.db.exists("Role", name):
			# desk_access: a user with only these roles is still a System User, so they reach the Apps screen.
			frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1}).insert(
				ignore_permissions=True
			)
			made.append(name)
	return made


def _ensure_issuer(erp_url: str) -> bool:
	"""Frappe names its issuer and its endpoints from the `frappe` Social Login Key's base URL, or else
	from the request's own host (`frappe/oauth.py` `get_server_url`). Behind frappe_docker's nginx the
	host is the site name, not the public one, so the base URL must be set. The key itself stays off:
	it only offers a "Log in with Frappe" button, which no one needs."""
	values = {
		"social_login_provider": "Frappe",
		"provider_name": "Frappe",
		"enable_social_login": 0,
		"custom_base_url": 1,
		"base_url": erp_url,
		"authorize_url": "/api/method/frappe.integrations.oauth2.authorize",
		"access_token_url": "/api/method/frappe.integrations.oauth2.get_token",
		"redirect_url": "/api/method/frappe.integrations.oauth2_logins.login_via_frappe",
		"api_endpoint": "/api/method/frappe.integrations.oauth2.openid_profile",
	}
	if not frappe.db.exists("Social Login Key", "frappe"):
		frappe.get_doc({"doctype": "Social Login Key", **values}).insert(ignore_permissions=True)
		return True
	key = frappe.get_doc("Social Login Key", "frappe")
	if all(key.get(field) == value for field, value in values.items()):
		return False
	key.update(values).save(ignore_permissions=True)
	return True


def _ensure_client(
	client_id: str, client_name: str, roles: list[str], hub_url: str, client_secret: str
) -> bool:
	values = {
		"app_name": client_name,
		# A trusted first-party client: no Allow/Deny screen, the person is already signed in to the ERP.
		"skip_authorization": 1,
		"scopes": "openid email profile",
		"redirect_uris": f"{hub_url}/signin-erp",
		"default_redirect_uri": f"{hub_url}/signin-erp",
		"grant_type": "Authorization Code",
		"response_type": "Code",
		"token_endpoint_auth_method": "Client Secret Post",
	}
	return _upsert_client(client_id, values, roles, client_secret)


def _ensure_program_client(
	client_id: str, client_name: str, redirect_uri: str, roles: list[str], client_secret: str
) -> bool:
	"""The client of a program staff sign in to with ERPNext. `all` is the scope Open WebUI asks for;
	`openid` makes Frappe issue the ID token."""
	values = {
		"app_name": client_name,
		"skip_authorization": 1,
		"scopes": "all openid",
		"redirect_uris": redirect_uri,
		"default_redirect_uri": redirect_uri,
		"grant_type": "Authorization Code",
		"response_type": "Code",
		# Open WebUI sends the secret in the body; Frappe reads a Basic header as an API key.
		"token_endpoint_auth_method": "Client Secret Post",
	}
	return _upsert_client(client_id, values, roles, client_secret)


def _upsert_client(client_id: str, values: dict, roles: list[str], client_secret: str) -> bool:
	"""Found by name first, so a second run keeps one client. Returns whether it wrote."""
	# Only a user who holds one of the roles may sign in at all.
	allowed_roles = sorted(roles)
	if not frappe.db.exists("OAuth Client", client_id):
		frappe.get_doc(
			{
				"doctype": "OAuth Client",
				**values,
				"client_secret": client_secret,
				"allowed_roles": [{"role": role} for role in allowed_roles],
			}
		).insert(ignore_permissions=True, set_name=client_id)
		return True
	client = frappe.get_doc("OAuth Client", client_id)
	secret = client.get_password("client_secret", raise_exception=False) or client.get("client_secret")
	if (
		all(client.get(field) == value for field, value in values.items())
		and secret == client_secret
		and sorted(row.role for row in client.allowed_roles) == allowed_roles
	):
		return False
	client.set("allowed_roles", [])
	client.update({**values, "client_secret": client_secret})
	for role in allowed_roles:
		client.append("allowed_roles", {"role": role})
	client.save(ignore_permissions=True)
	return True


def _write_site_config(wanted: dict[str, str]) -> list[str]:
	"""Returns the keys it wrote. A key that already holds its value is not written again."""
	written = []
	for key, value in wanted.items():
		if frappe.conf.get(key) != value:
			update_site_config(key, value)
			written.append(key)
	return written


def _origin(name: str, url: str) -> str:
	url = (url or "").strip().rstrip("/")
	if not _ORIGIN.fullmatch(url):
		raise SetupError(
			f"{name} must be one origin, such as https://hub.example.com (no path). Got: {url!r}."
		)
	return url


def _say(line: str) -> None:
	print(line, file=sys.stderr)


def _names(changed: list[str]) -> str:
	return ", ".join(changed) or "nothing"
