from dataclasses import dataclass
from pathlib import Path

from hub_agno.intent.classifier import Classifier
from hub_agno.intent.types.folder_problems import FolderProblems


@dataclass(frozen=True)
class RouterModels:
	"""A router's two models: `intent/` scores the caller's words, and `yes_no/` reads the answer to a yes or no
	question. A router that never asks one needs no `yes_no/`."""

	intent: Classifier
	yes_no: Classifier | None

	@classmethod
	def load(cls, path: Path) -> "RouterModels":
		"""Load the models under path; raise FolderProblems when one cannot be read."""
		try:
			intent = Classifier(path / "intent")
			yes_no = Classifier(path / "yes_no") if (path / "yes_no").exists() else None
		except (OSError, ValueError) as error:
			raise FolderProblems([str(error)]) from error

		return cls(intent, yes_no)
