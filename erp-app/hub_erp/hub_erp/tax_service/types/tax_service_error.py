# License: MIT


class TaxServiceError(Exception):
	"""The tax service could not give a tax: it is down, refused the call, or the document lacks what it needs.

	The message is for the person who saves the document. It never holds a key or a request body."""
