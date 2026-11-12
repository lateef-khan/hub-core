# License: MIT

from hub_erp.geolocation.types.service_error import ServiceError


class ServicesDown(ServiceError):
	"""Every address service that does the job is passed over, because its breaker is open, so none was asked
	(outages.py). `seconds` is how long until the first of them is asked again."""

	def __init__(self, message: str, seconds: float):
		super().__init__(message)
		self.seconds = seconds
