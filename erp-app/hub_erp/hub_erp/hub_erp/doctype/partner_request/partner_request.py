# License: MIT

from frappe.model.document import Document


class PartnerRequest(Document):
	"""One request to a partner: some lines of one Sales Order on one Partner point, and where it stands (Queued, Sent,
	Send failed, Refused, Cancelling, Cancelled, Cancel failed, Cancel refused). Only Hub Core makes and changes it
	(`shipping/partner_send.py`); its name is the reference an integration gives the partner, so a request sent twice
	is one order there."""
