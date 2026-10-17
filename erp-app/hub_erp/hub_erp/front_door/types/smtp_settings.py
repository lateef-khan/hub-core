# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class SmtpSettings:
	"""The mail server the ERP sends its email-link sign-in mail through."""

	host: str
	port: int
	user: str
	password: str
	sender: str
