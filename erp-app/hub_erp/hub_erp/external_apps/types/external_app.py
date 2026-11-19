# License: MIT

from pydantic import BaseModel, ConfigDict


class ExternalApp(BaseModel):
	"""One app the drawer opens in a frame inside ERPNext: one entry of the company app's `hub_erp_external_apps`,
	and one row of the External Apps Settings record. docs/erp-app/external-apps.md is its spec. Hub Core owns this
	shape, so an unknown field is refused: a typo would otherwise drop a field with no word.

	A field left out is empty here. The drawer's own rules (an app id, a title and a URL, each id once) are in
	validate_apps.py, which the record's save runs too."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	# The last part of the app's route, /desk/external-app/<app_id>. Lower case letters, digits and hyphens.
	app_id: str = ""
	title: str = ""
	# Where the browser loads the drawer icon from: /assets/<app>/<path under the app's public folder>.
	logo: str = ""
	# What the frame loads. `{hub_url}` and `{desk_url}` stand for the site config keys of the same names.
	url: str = ""
	# The roles that may open it. A user needs one of them; Administrator needs none.
	roles: tuple[str, ...] = ()
