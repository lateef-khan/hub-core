from dataclasses import dataclass


@dataclass(frozen=True)
class Doc:
	"""One doc of the company's docs tree: its id, its body without the head, and the tools its head names."""

	id: str
	body: str
	tools: tuple[str, ...] = ()
