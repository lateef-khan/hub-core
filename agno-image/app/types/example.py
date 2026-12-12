from pydantic import BaseModel, ConfigDict


class Example(BaseModel):
	"""One line of a company's examples file: a sentence a caller said and the label a person gave it. A line may hold
	more keys, such as where the sentence came from."""

	model_config = ConfigDict(extra="ignore", frozen=True)

	text: str
	label: str
