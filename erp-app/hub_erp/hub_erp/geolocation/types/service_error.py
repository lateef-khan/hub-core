# License: MIT


class ServiceError(Exception):
	"""An address service did not answer: no network, a refused key, too many calls, or no credit left. A text it cannot
	place is not an error: it gives no match.

	`out_of_credit` is true when the service said its quota is used up, so the admin's alert can say so."""

	def __init__(self, message: str, out_of_credit: bool = False):
		super().__init__(message)
		self.out_of_credit = out_of_credit
