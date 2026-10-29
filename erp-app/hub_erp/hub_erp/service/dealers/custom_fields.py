# License: MIT
"""The custom fields of the dealers, made on every install and migrate with the other service fields.

- Support Settings, section "Dealers": `dealer_group`, the Customer Group a dealer is in (`settings.py`).
- Serial No: `dealer`, the dealer the unit was sold through, and `shipped_on`, the day it left the company. The Register
  dialog shows both (`registration.unit_of_serial`). A delivery to a dealer fills them (`service/sales.py`); a company that
  loads shipments from another system fills them too.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hub_erp.purchasing.custom_fields import after
from hub_erp.service.dealers import settings

SERIAL_NO = "Serial No"
SUPPORT_SETTINGS = "Support Settings"
# The unit's owner: the dealer and the ship day follow it.
SERIAL_NO_ANCHOR = "customer"
# The last field of the warranty section, so the dealers section follows it.
SETTINGS_ANCHOR = "field_service_project"


def apply_dealer_fields() -> None:
	create_custom_fields(
		{
			SUPPORT_SETTINGS: after(support_settings_fields(), SETTINGS_ANCHOR),
			SERIAL_NO: after(serial_no_fields(), SERIAL_NO_ANCHOR),
		}
	)


def support_settings_fields() -> list[dict]:
	return [
		{"fieldname": "dealer_settings_section", "fieldtype": "Section Break", "label": "Dealers"},
		{
			"fieldname": settings.GROUP,
			"fieldtype": "Link",
			"options": "Customer Group",
			"label": "Dealer Customer Group",
			"description": "A dealer is a Customer in this group, or in a group under it. A delivery to a dealer starts "
			"no warranty: it starts when the end customer registers the unit.",
		},
	]


def serial_no_fields() -> list[dict]:
	return [
		{
			"fieldname": "dealer",
			"fieldtype": "Link",
			"options": "Customer",
			"label": "Sold Through",
			"search_index": 1,
			"description": "The dealer the unit was sold through. It stays when the end customer registers the unit.",
		},
		{
			"fieldname": "shipped_on",
			"fieldtype": "Date",
			"label": "Shipped On",
			"description": "The day the unit left the company, for a dealer or for the customer.",
		},
	]
