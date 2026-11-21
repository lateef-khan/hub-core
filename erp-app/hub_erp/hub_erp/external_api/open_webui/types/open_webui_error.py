# License: MIT

from hub_erp.external_api.types.external_api_error import ExternalApiError


class OpenWebUiError(ExternalApiError):
	"""Open WebUI said no (an HTTP error), gave an answer of the wrong shape, did not answer in time, or the agent's
	saved answer is an error or empty."""
