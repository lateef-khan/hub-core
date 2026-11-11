# License: MIT

from frappe.model.document import Document


class FulfillmentPointTab(Document):
	"""One stage of a Fulfillment Point's type: the name of its tab, and whether it shows (`shipping/layouts.py`)."""
