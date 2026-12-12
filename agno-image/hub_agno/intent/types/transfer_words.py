import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TransferWords(BaseModel):
	"""Words that send a transfer to one department, whatever the topic: a brand the department owns."""

	model_config = ConfigDict(extra="forbid")

	match: str = Field(description="a regex, matched without case against the call's words so far")
	department: str

	@field_validator("match")
	@classmethod
	def compiles(cls, match: str) -> str:
		try:
			re.compile(match)
		except re.error as error:
			raise ValueError(f"{match!r} is not a regex: {error}") from error

		return match
