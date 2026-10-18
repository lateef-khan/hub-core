# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ExternalApp:
	"""One app the drawer opens in a frame inside ERPNext: one row of the External Apps Settings record."""

	# The last part of the app's route, /desk/external-app/<app_id>. Lower case letters, digits and hyphens.
	app_id: str
	title: str
	# Where the browser loads the drawer icon from: /assets/<app>/<path under the app's public folder>.
	logo: str
	# What the frame loads. `{hub_url}` and `{desk_url}` stand for the site config keys of the same names.
	url: str
	# The roles that may open it. A user needs one of them; Administrator needs none.
	roles: tuple[str, ...]
