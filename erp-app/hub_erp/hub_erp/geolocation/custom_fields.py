# License: MIT
"""The fields of geolocation.

- Geolocation Settings (Frappe's own page): an "Address services" section with the services in the order they are asked
  (the Address Service table: each one's name, API key and Base URL), "Geocode addresses", the unit distances are shown in,
  and the tiles of every map (maps/tiles.py). Frappe's own "Enable Address Autocompletion" stays the on/off of the
  suggestions. Frappe's own Provider, API Key and Base URL are hidden: the table holds the services now, and Frappe's
  own search ("New Address" with autocompletion on) asks them too (autocomplete/frappe_search.py).
- Address: `latitude` and `longitude`, named so that Frappe's Map view shows Addresses, and how the point was set.
- Integration Request: `standby_service`, the service in use when an address service went down (`outages.py`), so a
  Notification of the admins can say it.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this declaration, and a
Property Setter is made only when its value differs, so a second run changes nothing.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from hub_erp.geolocation import registry
from hub_erp.geolocation.geocoding.address import FOUND, NOT_FOUND, SET_BY_HAND
from hub_erp.geolocation.settings import SERVICES_TABLE, SETTINGS

SERVICE_ROW = "Address Service"
INTEGRATION_REQUEST = "Integration Request"
# Frappe's own fields that the Address services table replaces.
FRAPPE_SERVICE_FIELDS = ("provider", "api_key", "base_url")


def apply_custom_fields() -> None:
	create_custom_fields(
		{
			SETTINGS: geolocation_settings_fields(),
			"Address": address_fields(),
			INTEGRATION_REQUEST: integration_request_fields(),
		}
	)

	for doctype, fieldname, prop, value, kind in property_setters():
		set_property(doctype, fieldname, prop, value, kind)


def property_setters() -> list[tuple[str, str, str, str, str]]:
	"""(DocType, field, property, value, property type) of each Property Setter."""
	hidden = [(SETTINGS, field, "hidden", "1", "Check") for field in FRAPPE_SERVICE_FIELDS]
	not_required = [(SETTINGS, field, "mandatory_depends_on", "", "Code") for field in FRAPPE_SERVICE_FIELDS]

	return [
		*hidden,
		*not_required,
		(
			SETTINGS,
			"enable_address_autocompletion",
			"description",
			"Suggestions under every Address Line 1 box, in the Desk and the shop, from the Address services below.",
			"Small Text",
		),
		(SERVICE_ROW, "service", "options", "\n".join(registry.service_names()), "Text"),
	]


def set_property(doctype: str, fieldname: str, prop: str, value: str, kind: str) -> None:
	now = frappe.db.get_value(
		"Property Setter", {"doc_type": doctype, "field_name": fieldname, "property": prop}, "value"
	)
	if now == value:
		return

	make_property_setter(doctype, fieldname, prop, value, kind)


def geolocation_settings_fields() -> list[dict]:
	return [
		{
			"fieldname": "address_services_section",
			"fieldtype": "Section Break",
			"label": "Address services",
			"insert_after": "api_key",
		},
		{
			"fieldname": SERVICES_TABLE,
			"fieldtype": "Table",
			"label": "Address Services",
			"options": SERVICE_ROW,
			"description": "Asked in this order, for suggestions and for points. When one is out of credit or does not "
			"answer, the next one is used, and an Integration Request records it, for a Notification you set up to "
			"fire on. A service that does only one of the two jobs is passed over for the other.",
			"insert_after": "address_services_section",
		},
		{
			"fieldname": "geocode_addresses",
			"fieldtype": "Check",
			"label": "Geocode addresses",
			"description": "Give each Address the point of its text when it is saved, for the maps and the distance to a contractor.",
			"insert_after": SERVICES_TABLE,
		},
		{
			"fieldname": "distance_unit",
			"fieldtype": "Select",
			"label": "Distance Unit",
			"options": "km\nmi",
			"default": "km",
			"insert_after": "geocode_addresses",
		},
		{
			"fieldname": "map_tiles_section",
			"fieldtype": "Section Break",
			"label": "Map Tiles",
			"insert_after": "distance_unit",
		},
		{
			"fieldname": "tile_url",
			"fieldtype": "Data",
			"label": "Tile URL",
			"description": "The tiles of every map, as an XYZ address such as https://tiles.example.org/{z}/{x}/{y}.png. "
			"Blank: OpenStreetMap's.",
			"insert_after": "map_tiles_section",
		},
		{
			"fieldname": "tile_attribution",
			"fieldtype": "Small Text",
			"label": "Tile Attribution",
			"description": "The credit line the tile provider asks for, shown in the corner of every map. HTML links are kept.",
			"depends_on": "tile_url",
			"insert_after": "tile_url",
		},
	]


def integration_request_fields() -> list[dict]:
	return [
		{
			"fieldname": "standby_service",
			"fieldtype": "Data",
			"label": "Service In Use",
			"read_only": 1,
			"description": "For an address service that went down: the service asked next. Empty: none is left.",
			"insert_after": "request_description",
		},
	]


def address_fields() -> list[dict]:
	return [
		{
			"fieldname": "map_section",
			"fieldtype": "Section Break",
			"label": "Map",
			"collapsible": 1,
			"insert_after": "links",
		},
		{
			"fieldname": "latitude",
			"fieldtype": "Float",
			"label": "Latitude",
			"precision": "7",
			"no_copy": 1,
			"insert_after": "map_section",
		},
		{
			"fieldname": "longitude",
			"fieldtype": "Float",
			"label": "Longitude",
			"precision": "7",
			"no_copy": 1,
			"insert_after": "latitude",
		},
		{"fieldname": "map_column", "fieldtype": "Column Break", "insert_after": "longitude"},
		{
			"fieldname": "geocode_status",
			"fieldtype": "Select",
			"label": "Point",
			"options": f"\n{FOUND}\n{NOT_FOUND}\n{SET_BY_HAND}",
			"description": f"{SET_BY_HAND}: the point above is kept when the address changes.",
			"no_copy": 1,
			"insert_after": "map_column",
		},
		{
			"fieldname": "geocoded_hash",
			"fieldtype": "Data",
			"label": "Geocoded Text",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"insert_after": "geocode_status",
		},
	]
