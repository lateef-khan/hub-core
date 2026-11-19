# License: MIT

from pydantic import BaseModel, ConfigDict, Field

# Each field goes into an ERPNext Data field, which holds 140 characters.
FIELD_LENGTH = 140


class GuestPlace(BaseModel):
	"""A shipping or billing address as the guest typed it on the "Your details" card (`public/js/guest_checkout.js`).
	The card owns this shape, so an unknown field is refused. The Address DocType still checks the values on save."""

	model_config = ConfigDict(
		extra="forbid", frozen=True, str_strip_whitespace=True, str_max_length=FIELD_LENGTH
	)

	line1: str = Field(min_length=1)
	line2: str = ""
	city: str = Field(min_length=1)
	state: str = ""
	pincode: str = ""
	country: str = Field(min_length=1)
