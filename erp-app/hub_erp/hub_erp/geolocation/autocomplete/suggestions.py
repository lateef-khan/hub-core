# License: MIT
"""The suggestions under an address box, and the address a picked one fills in.

`suggest` asks the first address service that answers (registry.py) and cleans each place (normalize.py). Each place is
kept in the framework's cache for KEEP_SECONDS under its id, so `pick` costs no second call; a service that can look a place up
by its id (LocationIQ) is asked when the kept one is gone. When autocompletion is off, the text is too short or too long,
or no service answers, there are no suggestions and the box stays a plain text box.

The credit line names only the service that answered, unless its row has "Show Service Credit" off, and OpenStreetMap's
credit comes with every answer of OpenStreetMap data (`osm`).
"""

from dataclasses import asdict

import frappe

from hub_erp.geolocation import registry
from hub_erp.geolocation.places import cleaned
from hub_erp.geolocation.service import SUGGEST
from hub_erp.geolocation.settings import read_settings
from hub_erp.geolocation.types.place import Place
from hub_erp.geolocation.types.service_error import ServiceError

MIN_LETTERS = 3
MAX_LETTERS = 200
KEEP_SECONDS = 3600
KEPT = "hub_erp_address_suggestion"
# A suggestion's id is the service's name and its own id of the place.
SEPARATOR = "|"


def suggest(text: str) -> dict:
	"""{"enabled", "answered", "places": [{"id", "main", "sub"}], "credit": {"text", "url"} or None, "osm"}. `enabled` is
	False when autocompletion is off, so the page stops asking; `answered` is False when no service was asked or answered,
	so the box stays a plain text box."""
	text = " ".join((text or "").split())
	read = read_settings()
	if not read.autocomplete:
		return {**empty(), "enabled": False}

	if not MIN_LETTERS <= len(text) <= MAX_LETTERS:
		return empty()

	try:
		name, found = registry.ask_in_order(SUGGEST, lambda service: service.suggest(text))
	except ServiceError:
		return empty()

	places = [cleaned(name, place) for place in found]
	for place in places:
		frappe.cache.set_value(kept_key(suggestion_id(place)), asdict(place), expires_in_sec=KEEP_SECONDS)

	credit, url = registry.attribution_of(name)
	service_class = registry.service_class(name)
	return {
		"enabled": True,
		"answered": True,
		"places": [shown(place) for place in places],
		"credit": {"text": credit, "url": url} if credit and name not in read.hidden_credits else None,
		"osm": bool(service_class and service_class.osm_data),
	}


def pick(id: str, text: str = "") -> dict | None:
	"""The Address fields of the suggestion `id`: {"address_line1", "city", "county", "state", "pincode", "country"},
	with only the ones the service gave. None when the suggestion is gone and its service cannot look it up. `text` is
	what the person typed: its house number is kept when the place is a whole street with none."""
	place = kept(id) or looked_up(id)

	return address_fields(place, text) if place else None


def empty() -> dict:
	return {"enabled": True, "answered": False, "places": [], "credit": None, "osm": False}


def suggestion_id(place: Place) -> str:
	return f"{place.service}{SEPARATOR}{place.id}"


def kept_key(id: str) -> str:
	return f"{KEPT}:{id}"


def kept(id: str) -> Place | None:
	found = frappe.cache.get_value(kept_key(id), expires=True)

	return Place(**found) if found else None


def looked_up(id: str) -> Place | None:
	name, _separator, own_id = (id or "").partition(SEPARATOR)
	service = next(
		(service for service_name, service in registry.in_order(SUGGEST) if service_name == name), None
	)
	if not service or not own_id:
		return None

	try:
		place = service.pick(own_id)
	except ServiceError:
		return None

	return cleaned(name, place) if place else None


def shown(place: Place) -> dict:
	"""A row of the list: the street in bold and the rest of the label under it."""
	main = place.line1 or place.label.split(",")[0]
	rest = ", ".join(
		part
		for part in (place.city, " ".join(filter(None, (place.state, place.postcode))), place.country)
		if part
	)

	return {"id": suggestion_id(place), "main": main, "sub": rest or place.label}


def address_fields(place: Place, text: str = "") -> dict:
	values = {
		"address_line1": with_typed_number(place.line1, text),
		"city": place.city,
		"county": place.county,
		"state": place.state,
		"pincode": place.postcode,
		"country": place.country,
	}

	return {field: value for field, value in values.items() if value}


def with_typed_number(line1: str, text: str) -> str:
	"""`line1` with the house number the person typed in front, when `line1` has none: OpenStreetMap often knows the street
	but not the building, and the pick must not drop the number."""
	words = (text or "").split()
	if not line1 or line1[0].isdigit() or not words or not words[0][0].isdigit():
		return line1

	return f"{words[0]} {line1}"
