from dataclasses import dataclass, field
from typing import Any, Literal

Step = Literal["answer", "say", "agent"]


@dataclass(frozen=True)
class Turn:
	"""What the selector picked for one sentence, for the step that answers it.

	`text` is the sentence the step answers: after a "did you mean" yes, the first sentence, not the yes. `say` is the
	template the say step renders, with `data`. `asked` holds the slots already asked for in this question.
	"""

	step: Step
	label: str
	score: float
	text: str
	slots: dict[str, str] = field(default_factory=dict)
	ranked: tuple[tuple[str, float], ...] = ()
	say: str | None = None
	data: dict[str, Any] = field(default_factory=dict)
	asked: tuple[str, ...] = ()
	confirmed: bool = False
	denied: bool = False
