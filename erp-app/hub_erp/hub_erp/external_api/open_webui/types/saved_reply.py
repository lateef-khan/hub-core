# License: MIT

from pydantic import BaseModel, Field

from hub_erp.external_api.open_webui.types.reply_item import ReplyItem
from hub_erp.external_api.types.text import Text


class SavedReply(BaseModel):
	"""The agent's answer as Open WebUI saved it in the chat (`history.messages[<reply id>]`). Unknown fields are
	ignored."""

	content: Text = ""
	error: dict | str | bool | None = None
	output: list[ReplyItem] = Field(default_factory=list)

	def text(self) -> str:
		"""What the model wrote last: the last `message` item, else `content`. Unlike the hub program's answer text
		(rust/crates/open-webui), it never falls back to a tool's result: the answer is the model's own words."""
		for item in reversed(self.output):
			if item.type == "message":
				return "".join(part.text for part in item.content if part.type == "output_text").strip()
		return self.content.strip()

	def tool_names(self) -> list[str]:
		"""The tools the model called, in order."""
		return [
			item.name
			for item in self.output
			if item.type == "function_call" and item.name and not item.hidden
		]

	def error_text(self) -> str:
		if isinstance(self.error, dict):
			return str(self.error.get("content") or self.error)
		return str(self.error)
