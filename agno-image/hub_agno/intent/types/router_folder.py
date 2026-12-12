from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import TypeAdapter, ValidationError

from hub_agno.intent.docs_tree import DocsTree
from hub_agno.intent.templates import CHANNELS, Templates
from hub_agno.intent.types.folder_problems import FolderProblems
from hub_agno.intent.types.intent_config import IntentConfig

Facts = dict[str, str | int | float]


def read_yaml(path: Path, shape: type | TypeAdapter) -> tuple[object, list[str]]:
	"""Return the file's value in its shape, or None and one line for each thing wrong with it."""
	try:
		data = yaml.safe_load(path.read_text())
	except yaml.YAMLError as error:
		return None, [f"{path.name} is not YAML: {error}"]

	adapter = shape if isinstance(shape, TypeAdapter) else TypeAdapter(shape)

	try:
		return adapter.validate_python(data), []
	except ValidationError as error:
		return None, [
			f"{path.name}: {'.'.join(str(part) for part in line['loc']) or 'the file'}: {line['msg']}"
			for line in error.errors()
		]


@dataclass(frozen=True)
class RouterFolder:
	"""A company's intent router folder: intents.yaml, templates/, docs/, prompt.md, and maybe facts.yaml (the fact
	name to its value, for the templates) and `channel/<voice|text>.md` (the agent's rules for the caller's
	channel, after prompt.md)."""

	path: Path
	config: IntentConfig
	templates: Templates
	docs: DocsTree
	prompt: str
	facts: Facts
	channels: dict[str, str] = field(default_factory=dict)

	@classmethod
	def read(cls, path: Path) -> "RouterFolder":
		"""Read the folder; raise FolderProblems naming each part that is missing or cannot be read."""
		problems = [
			f"there is no {name}"
			for name in ("intents.yaml", "prompt.md", "templates/", "docs/")
			if not (path / name).exists()
		]

		if problems:
			raise FolderProblems(problems)

		config, problems = read_yaml(path / "intents.yaml", IntentConfig)
		facts: object = {}

		if (path / "facts.yaml").exists():
			facts, facts_problems = read_yaml(path / "facts.yaml", Facts)
			problems += facts_problems

		try:
			docs = DocsTree(path / "docs")
		except ValueError as error:
			problems.append(str(error))

		if problems:
			raise FolderProblems(problems)

		channels = {
			channel: (path / "channel" / f"{channel}.md").read_text()
			for channel in CHANNELS
			if (path / "channel" / f"{channel}.md").is_file()
		}

		return cls(
			path,
			config,
			Templates(path / "templates"),
			docs,
			(path / "prompt.md").read_text(),
			facts,
			channels,
		)
