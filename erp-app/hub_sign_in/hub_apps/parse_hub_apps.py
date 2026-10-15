# License: MIT
"""The site's `hub_apps`: the apps the Hub may sign in to, as app id to landing path.

Nothing here imports Frappe.
"""

import json
import re
from collections.abc import Mapping

# What the site did before it had `hub_apps`: one app, the desk.
DEFAULT_APPS: Mapping[str, str] = {"erp": "/desk"}

# The same shape the Launcher accepts for an app id (`isHubAppId`).
_APP_ID = re.compile(r"[a-z][a-z0-9-]*")
# A local path below the root: no scheme or host, no `//`, no backslash, no query or fragment.
_APP_PATH = re.compile(r"/[^\s\\?#/][^\s\\?#]*")


def parse_hub_apps(value: object) -> dict[str, str]:
	"""The site's `hub_apps` as app id to landing path.

	Unset gives `DEFAULT_APPS`. A JSON string (what `bench set-config` stores) or a dict is read; an
	entry whose id or path is not well formed is dropped, and anything else gives no apps at all, so
	every note is refused rather than guessed at.
	"""
	if value is None:
		return dict(DEFAULT_APPS)
	if isinstance(value, str):
		try:
			value = json.loads(value)
		except ValueError:
			return {}
	if not isinstance(value, dict):
		return {}
	return {
		app: path
		for app, path in value.items()
		if isinstance(app, str)
		and _APP_ID.fullmatch(app)
		and isinstance(path, str)
		and _APP_PATH.fullmatch(path)
	}
