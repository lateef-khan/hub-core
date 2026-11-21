# License: MIT

from pydantic import BaseModel

from hub_erp.external_api.types.text import Text


class ReplyPart(BaseModel):
	"""One part of an output item of a saved answer; the model's own words are `output_text` parts. Unknown fields are
	ignored."""

	type: Text = ""
	text: Text = ""
