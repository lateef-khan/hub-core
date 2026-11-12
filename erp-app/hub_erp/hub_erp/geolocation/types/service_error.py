# License: MIT

from hub_erp.geolocation.types.failure_kind import FailureKind


class ServiceError(Exception):
	"""An address service did not answer: no network, a refused key, too many calls, or no credit left. A text it cannot
	place is not an error: it gives no match.

	`kind` says why, so the admins' alert can say so; it is None for an error that is not one service's answer."""

	def __init__(self, message: str, kind: FailureKind | None = None):
		super().__init__(message)
		self.kind = kind
