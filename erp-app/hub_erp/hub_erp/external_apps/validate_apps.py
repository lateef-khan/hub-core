# License: MIT

import re
from collections.abc import Sequence

from hub_erp.external_apps.site_urls import PLACEHOLDERS
from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp

_APP_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
_PLACEHOLDER = re.compile(r"\{(\w*)\}")


def validate_apps(apps: Sequence[ExternalApp]) -> None:
	"""Raises AppListError for the first thing in the list the drawer could not use."""
	seen = set()
	for app in apps:
		if not _APP_ID.fullmatch(app.app_id):
			raise AppListError(
				f"App id '{app.app_id}' must be lower case letters, digits and hyphens, such as 'desk'."
			)
		if app.app_id in seen:
			raise AppListError(f"App id '{app.app_id}' is in the list twice.")
		seen.add(app.app_id)
		if not app.title.strip():
			raise AppListError(f"App '{app.app_id}' has no title.")
		if not app.url.strip():
			raise AppListError(f"App '{app.app_id}' has no URL.")
		for name in _PLACEHOLDER.findall(app.url):
			if name not in PLACEHOLDERS:
				raise AppListError(
					f"The URL of '{app.app_id}' has {{{name}}}. Use {' or '.join('{' + p + '}' for p in PLACEHOLDERS)}."
				)
