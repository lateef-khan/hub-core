# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class WizardSettings:
	"""What the setup wizard asks a person on a new site."""

	company_name: str
	company_abbr: str
	country: str
	currency: str
	time_zone: str
	# A Frappe language code such as "en". The wizard wants the language's name, so wizard.py looks it up.
	language_code: str
