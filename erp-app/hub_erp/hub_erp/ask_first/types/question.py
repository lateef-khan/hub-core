# License: MIT

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Question(BaseModel):
	"""One question of `hub_erp_ask_first`: a framework dialog field, plus an optional `options_method`. The section "Ask
	first" in docs/erp-app/company-hooks.md is its spec. Hub Core owns this shape, so an unknown key is refused: a
	misspelt key or `fieldtype` would otherwise turn the server's check of the answer off without a word."""

	model_config = ConfigDict(extra="forbid", frozen=True)

	fieldname: str = Field(min_length=1)
	# A Select answer is one of its options and a Link answer a record of its list (answers.py). The rest are free text,
	# numbers, a tick or a date.
	fieldtype: Literal[
		"Select", "Link", "Data", "Small Text", "Text", "Int", "Float", "Check", "Date", "Datetime"
	]
	label: str | None = None
	# A Select's options (a text, one per line, or a list of texts or of {"value", "label"}), or a Link's DocType.
	options: str | list[str | dict[str, Any]] | None = None
	# A whitelisted method of the company app: a Select's options, or a Link's filters.
	options_method: str | None = Field(default=None, min_length=1)
	reqd: bool = False

	@model_validator(mode="after")
	def _link_names_its_doctype(self) -> Question:
		if self.fieldtype == "Link" and not (isinstance(self.options, str) and self.options):
			raise ValueError("a Link question needs its DocType in options")

		return self
