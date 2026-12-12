"""The company's answer templates: `<name>.j2`, and `<name>.voice.j2` or `<name>.text.j2` only where a channel's
words must differ."""

from pathlib import Path

import jinja2
from jinja2 import meta

CHANNELS = ("voice", "text")


class Templates:
	def __init__(self, folder: Path) -> None:
		self.folder = folder
		self.env = jinja2.Environment(
			loader=jinja2.FileSystemLoader(str(folder)),
			undefined=jinja2.StrictUndefined,
			autoescape=False,
			trim_blocks=True,
			lstrip_blocks=True,
		)

	def names(self) -> set[str]:
		"""Return the names that have a default template."""
		return {
			path.name.removesuffix(".j2") for path in self.folder.glob("*.j2") if path.name.count(".") == 1
		}

	def files(self, name: str) -> list[str]:
		"""Return the template's files: the default, then each channel's override that exists."""
		overrides = [f"{name}.{channel}.j2" for channel in CHANNELS]

		return [f"{name}.j2"] + [file for file in overrides if (self.folder / file).is_file()]

	def render(self, name: str, channel: str, values: dict) -> str:
		"""Return the channel's words on one line: an if-block leaves line breaks that a voice would pause on."""
		override = f"{name}.{channel}.j2"
		file = override if (self.folder / override).is_file() else f"{name}.j2"

		return " ".join(self.env.get_template(file).render(**values).split())

	def variables(self, file: str) -> set[str]:
		"""Return every value one template file uses."""
		return meta.find_undeclared_variables(self.env.parse((self.folder / file).read_text()))
