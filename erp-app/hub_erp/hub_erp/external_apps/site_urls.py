# License: MIT
"""The `{hub_url}` and `{desk_url}` of an app's frame address, and the frames that sign a user out."""

import re
from collections.abc import Mapping

from hub_erp.external_apps.types.site_urls import SiteUrls

PLACEHOLDERS = ("hub_url", "desk_url")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")

# The Hub's own page on its origin: it ends the Open WebUI session and removes the token that the
# app keeps in the browser, so the next visit does not sign the user in again.
HUB_SIGN_OUT = "/desk/sign-out-chat"
DESK_SIGN_OUT = "/hub/sign-out"


def read_site_urls(conf: Mapping) -> SiteUrls:
	"""The two addresses of the site config, trimmed, with no trailing slash."""
	return SiteUrls(hub_url=_clean(conf.get("hub_url")), desk_url=_clean(conf.get("desk_url")))


def resolve_url(url: str, site_urls: SiteUrls) -> str | None:
	"""`url` with its placeholders filled in, or None while the site config has no value for one of them."""
	values = {"hub_url": site_urls.hub_url, "desk_url": site_urls.desk_url}
	names = _PLACEHOLDER.findall(url)
	if any(not values.get(name) for name in names):
		return None
	return _PLACEHOLDER.sub(lambda match: values[match.group(1)], url)


def sign_out_urls(site_urls: SiteUrls) -> list[str]:
	"""The pages ERPNext loads in hidden frames when a user signs out, so the other apps sign them out too.

	Desk's page is added only when `desk_url` is set. A site without front-door setup signs out of ERPNext only.
	"""
	if not site_urls.hub_url:
		return []
	urls = [site_urls.hub_url + HUB_SIGN_OUT]
	if site_urls.desk_url:
		urls.append(site_urls.desk_url + DESK_SIGN_OUT)
	return urls


def _clean(value) -> str:
	return str(value or "").strip().rstrip("/")
