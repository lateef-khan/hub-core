# License: MIT

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from hub_erp.shop.guest.types.guest_place import FIELD_LENGTH, GuestPlace

# The domain's first dot (after its first character) splits it, so the match cannot backtrack.
Email = Annotated[
	str,
	StringConstraints(to_lower=True, pattern=r"^[^@\s]+@[^@\s][^@\s.]*\.[^@\s]{2,}$"),
]


class GuestDetails(BaseModel):
	"""The guest's form on the "Your details" card (`public/js/guest_checkout.js`): email, name, phone, company and
	the addresses. The card owns this shape, so an unknown field is refused. Text is trimmed, and text that is too
	long is refused, not cut."""

	model_config = ConfigDict(
		extra="forbid", frozen=True, str_strip_whitespace=True, str_max_length=FIELD_LENGTH
	)

	email: Email
	full_name: str = Field(min_length=1)
	phone: str = Field(min_length=1)
	company_name: str = ""
	shipping: GuestPlace
	billing_same: bool = True
	# None: billing is the shipping address.
	billing: GuestPlace | None = Field(default=None, validate_default=True)

	@field_validator("billing", mode="before")
	@classmethod
	def read_only_when_separate(cls, value, info: ValidationInfo):
		# The card always sends the billing boxes, filled in or not; they count only when billing is not the same.
		if info.data.get("billing_same", True):
			return None

		if value is None:
			raise PydanticCustomError("missing", "Field required")

		return value
