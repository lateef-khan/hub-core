# License: MIT

from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator


class ServiceAnswer(BaseModel):
	"""A part of an address service's answer. The service owns the shape, so a field we do not read is ignored. A field
	it leaves out or sends as null takes the model's default (a blank text), and an id it sends as a number is read as
	text. Any other wrong shape is a `ValidationError`, which `AddressService.get_json` turns into a bad answer."""

	model_config = ConfigDict(extra="ignore", frozen=True, coerce_numbers_to_str=True)

	@model_validator(mode="before")
	@classmethod
	def null_is_left_out(cls, data: Any) -> Any:
		if isinstance(data, dict):
			return {key: value for key, value in data.items() if value is not None}

		return data
