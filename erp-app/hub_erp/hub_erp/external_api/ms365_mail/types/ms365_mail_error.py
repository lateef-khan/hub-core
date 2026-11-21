# License: MIT

from hub_erp.external_api.types.external_api_error import ExternalApiError


class Ms365MailError(ExternalApiError):
	"""Hub Core's mail server said no (an HTTP error, a JSON-RPC error or a tool result with `isError`, which holds
	Microsoft Graph's status), gave an answer of the wrong shape, or could not be reached."""
