# License: MIT

from enum import StrEnum


class FailureKind(StrEnum):
	"""Why an address service did not answer. It gives the Description (`request_description`) of the Integration Request
	that records an outage (outages.py)."""

	TIMEOUT = "timed out"
	NO_NETWORK = "no network"
	RATE_LIMIT = "too many calls"
	OUT_OF_CREDIT = "out of credit"
	REFUSED_KEY = "refused the API key"
	SERVER_ERROR = "server error"
	BAD_ANSWER = "bad answer"

	@property
	def passes(self) -> bool:
		"""True for a failure that often passes in a moment, so one more call soon may answer."""
		return self in (FailureKind.TIMEOUT, FailureKind.NO_NETWORK, FailureKind.SERVER_ERROR)

	@property
	def lasts(self) -> bool:
		"""True when the service itself said no: asking again before its time is up will not help."""
		return self in (FailureKind.OUT_OF_CREDIT, FailureKind.RATE_LIMIT, FailureKind.REFUSED_KEY)
