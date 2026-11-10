# License: MIT
"""The custom fields of geocoding.

- Geolocation Settings (Frappe's own page, which already names the provider and its key for address autocomplete):
  "Geocode addresses", the Geocoding Provider (blank: Frappe's own Provider), the unit distances are shown in, and the
  tiles of every map (maps/tiles.py).
- Address: `latitude` and `longitude`, named so that Frappe's Map view shows Addresses, and how the point was set.

Frappe's `create_custom_fields` makes a field that is missing and brings one that is there back to this declaration, so a
second run changes nothing. No Frappe field is changed.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.geocoding import registry
from hub_erp.geocoding.address import FOUND, NOT_FOUND, SET_BY_HAND


def apply_custom_fields() -> None:
	create_custom_fields({"Geolocation Settings": geolocation_settings_fields(), "Address": address_fields()})


def geolocation_settings_fields() -> list[dict]:
	return [
		{
			"fieldname": "geocoding_section",
			"fieldtype": "Section Break",
			"label": "Geocoding",
			"insert_after": "base_url",
		},
		{
			"fieldname": "geocode_addresses",
			"fieldtype": "Check",
			"label": "Geocode addresses",
			"description": "Give each Address the point of its text when it is saved, for the maps and the distance to a contractor.",
			"insert_after": "geocoding_section",
		},
		{
			"fieldname": "geocoding_provider",
			"fieldtype": "Select",
			"label": "Geocoding Provider",
			"options": "\n" + "\n".join(registry.geocoder_names()),
			"description": "Blank: the Provider above. Its API Key or Base URL is used.",
			"insert_after": "geocode_addresses",
		},
		{
			"fieldname": "distance_unit",
			"fieldtype": "Select",
			"label": "Distance Unit",
			"options": "km\nmi",
			"default": "km",
			"insert_after": "geocoding_provider",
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
