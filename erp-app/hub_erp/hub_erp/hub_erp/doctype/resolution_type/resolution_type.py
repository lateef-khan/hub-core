# License: MIT

from frappe.model.document import Document


class ResolutionType(Document):
	"""One way a case is solved without sending anything or anyone, such as "Reset or setting". The list is the company's;
	"Solved remotely" on an Issue (`hub_erp.service.solve_remotely`) asks for one."""
