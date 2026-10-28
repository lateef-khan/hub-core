# License: MIT

from frappe.model.document import Document


class ContractorOffer(Document):
	"""One job offered to one contractor, with the time to reply: Offered, then Accepted, Declined, Expired, or
	Withdrawn when a person books the job another way (`service/contractors/offers.py`).

	Only the code makes and changes an offer. The job is a reference, so an offer can serve other records later."""
