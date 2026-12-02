# License: MIT

from hub_erp.shipping.tracking.types.failure_code import FailureCode


class TrackingError(Exception):
	"""A provider could not give the status: the number is unknown to it, it is down, or it refused the key.

	The message is for the person who opened the card or the agent that asked. It never holds a key, a URL with a key
	or a request body."""

	def __init__(self, code: FailureCode, message: str):
		super().__init__(message)
		self.code = code
