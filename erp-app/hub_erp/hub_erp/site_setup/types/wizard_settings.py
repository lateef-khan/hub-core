# License: MIT

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from pydantic_core import PydanticCustomError


class WizardSettings(BaseModel):
	"""What the setup wizard asks a person on a new site: the company app's `hub_erp_company`. The row of
	`hub_erp_company` in docs/erp-app/company-hooks-setup.md is its spec. Hub Core owns this shape, so an unknown field is
	refused: a misspelt `fiscal_year_start` would otherwise give a calendar year with no word."""

	model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

	company_name: str
	company_abbr: str
	country: str
	currency: str
	time_zone: str
	# A framework language code such as "en". The wizard wants the language's name, so wizard.py looks it up.
	language_code: str
	# The month-day the fiscal year starts on, such as "04-01". The default is a calendar year.
	fiscal_year_start: str = "01-01"
	chart_of_accounts: str = "Standard"

	@model_validator(mode="before")
	@classmethod
	def _blank_is_not_set(cls, data: Any) -> Any:
		if not isinstance(data, dict):
			return data

		return {key: value for key, value in data.items() if not _is_blank(value)}

	@field_validator("fiscal_year_start")
	@classmethod
	def _a_month_day_every_year_has(cls, value: str) -> str:
		"""A month-day, "MM-DD", of a day every year has, so not 02-29."""
		if not re.fullmatch(r"\d\d-\d\d", value):
			raise PydanticCustomError("month_day", "not a month-day")

		month, day = (int(part) for part in value.split("-"))
		try:
			date(2001, month, day)
		except ValueError:
			raise PydanticCustomError("month_day", "not a month-day") from None

		return value


def _is_blank(value: Any) -> bool:
	return value is None or (isinstance(value, str) and not value.strip())
