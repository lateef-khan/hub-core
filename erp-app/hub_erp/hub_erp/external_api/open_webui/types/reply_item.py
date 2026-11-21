# License: MIT

from pydantic import BaseModel, Field

from hub_erp.external_api.open_webui.types.reply_part import ReplyPart
from hub_erp.external_api.types.text import Text


class ReplyItem(BaseModel):
	"""One output item of a saved answer: the model's words (`message`), its thinking (`reasoning`), a tool it called
	(`function_call`, with the tool's `name`; `hidden` when Open WebUI added it itself) or a tool's result. Unknown
	fields are ignored."""

	type: Text = ""
	name: Text = ""
	hidden: bool = False
	content: list[ReplyPart] = Field(default_factory=list)
