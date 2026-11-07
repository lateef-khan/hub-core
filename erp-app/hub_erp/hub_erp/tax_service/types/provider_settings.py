# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSettings:
	"""The credentials of Tax Service Settings, as a provider reads them."""

	account_id: str
	license_key: str
	company_code: str
	# "Sandbox" or "Production".
	environment: str

	def __repr__(self) -> str:
		# A log line or a traceback must never show the key.
		return f"ProviderSettings(company_code={self.company_code!r}, environment={self.environment!r})"
