from dataclasses import dataclass, field


@dataclass
class LoadingEntry:
	"""The entry of agents.json whose module the loader is importing, and the keyed toolkits that import makes."""

	name: str
	keyed_tools: list = field(default_factory=list)
