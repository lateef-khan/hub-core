# License: MIT

from pydantic import BaseModel, ConfigDict


class ItemsAnswer(BaseModel):
	"""What an agent's `<name>-items` workflow answers: the inputs of this run, one run of the agent each. A dict goes
	to the agent as its JSON, a string as it is."""

	model_config = ConfigDict(extra="forbid")

	items: list[dict | str]
