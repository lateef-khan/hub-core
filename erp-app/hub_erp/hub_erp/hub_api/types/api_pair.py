# License: MIT

from typing import NamedTuple


class ApiPair(NamedTuple):
	"""A Frappe API key and its secret. The Hub calls ERPNext with them."""

	key: str
	secret: str
