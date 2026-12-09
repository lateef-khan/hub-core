# License: MIT

from hub_erp.external_api.types.external_api_error import ExternalApiError


class AgnoError(ExternalApiError):
	"""The AgentOS said no (an HTTP error), could not be reached, gave no answer in time, or the run failed, waits for a
	person or gave an empty answer."""
