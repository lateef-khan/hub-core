# License: MIT


class ExternalApiError(Exception):
	"""An outside service that a client in `external_api/` calls said no, gave an answer of the wrong shape, or did
	not answer. Each client raises its own kind of it, so a caller that uses more than one client can catch this one.

	The message is for a log. It never holds a key or a token."""
