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
	# The month-day the fiscal year starts on, such as "04-01". The default is a calendar year.
	fiscal_year_start: str = "01-01"
	chart_of_accounts: str = "Standard"
