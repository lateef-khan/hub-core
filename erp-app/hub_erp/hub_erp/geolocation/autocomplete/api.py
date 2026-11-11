# License: MIT
"""The two calls the shared suggestion helper makes (public/js/address_autocomplete.js), from the Desk and from the shop.

Every caller is signed in: a shop guest is a throwaway shopper by the time the cart shows its address boxes
(shop/guest/shopper.py). Each person and each network address has its own limit, so a bot cannot spend the services'
free quota. The service's key never leaves the server.
"""

import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import get_build_version

from hub_erp.geolocation.autocomplete import suggestions

WINDOW_SECONDS = 10 * 60
# A person types an address in 3 to 6 calls (the helper waits for a pause in the typing).
CALLS_PER_PERSON = 150
# Many Desk users can share one office network.
CALLS_PER_NETWORK = 600
MAX_ID_LETTERS = 300
NETWORK_LIMIT = "hub_erp.address_suggestions.network"


@frappe.whitelist(methods=["GET"])
@rate_limit(limit=CALLS_PER_PERSON, seconds=WINDOW_SECONDS, user_based=True, ip_based=False)
@rate_limit(limit=CALLS_PER_NETWORK, seconds=WINDOW_SECONDS, endpoint=NETWORK_LIMIT)
def suggest(text: str) -> dict:
	# `assets`: the build, so the page loads the list's script and style of this build, not an old cached one.
	return {**suggestions.suggest(text), "assets": get_build_version()}


@frappe.whitelist(methods=["GET"])
@rate_limit(limit=CALLS_PER_PERSON, seconds=WINDOW_SECONDS, user_based=True, ip_based=False)
@rate_limit(limit=CALLS_PER_NETWORK, seconds=WINDOW_SECONDS, endpoint=NETWORK_LIMIT)
def pick(id: str, text: str = "") -> dict | None:
	if len(id or "") > MAX_ID_LETTERS:
		return None

	return suggestions.pick(id, text[: suggestions.MAX_LETTERS])
