import json
from typing import Literal

from pydantic import BaseModel, ConfigDict

from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.turn import Turn
from hub_agno.intent.types.turn_answer import TurnAnswer

PREFIX = "hub_core.router."
ATTRIBUTES = {
	"router": f"{PREFIX}name",
	"channel": f"{PREFIX}channel",
	"intent": f"{PREFIX}intent",
	"score": f"{PREFIX}score",
	"route": f"{PREFIX}route",
	"first_turn": f"{PREFIX}first_turn",
	"transfer_department": f"{PREFIX}transfer.department",
	"transfer_by": f"{PREFIX}transfer.by",
	"unclear": f"{PREFIX}unclear",
	"error_type": "error.type",
	"first_words_seconds": f"{PREFIX}first_words_seconds",
	"turn_seconds": f"{PREFIX}turn_seconds",
}
EVENT = "intent_router_turn"


class TurnRecord(BaseModel):
	"""The facts of one router turn, for its trace span and its log line. They are names from the company's folder,
	scores and seconds, never the caller's words, name, phone or e-mail.

	`route` is how the turn answered, and None for a failed turn. `transfer_by` says who chose a transfer: the router's
	rules or the agent. `first_words_seconds` is None when a failed turn said nothing. `error_type` is the exception
	class of a failed turn, `TimeoutError` for an agent that took too long.
	"""

	model_config = ConfigDict(extra="forbid", frozen=True)

	router: str
	channel: Literal["voice", "text"]
	intent: str
	score: float
	route: Literal["answer", "ask", "agent"] | None
	first_turn: bool
	transfer_department: str | None = None
	transfer_by: Literal["router", "agent"] | None = None
	unclear: bool = False
	error_type: str | None = None
	first_words_seconds: float | None = None
	turn_seconds: float

	@classmethod
	def finished(cls, router: str, caller: Caller, answer: TurnAnswer, first_turn: bool) -> "TurnRecord":
		"""Return the record of a turn that answered, from its answer with the seconds the step set."""
		department = answer.data.get("department") if answer.data.get("action") == "transfer" else None

		return cls(
			router=router,
			channel=caller.channel,
			intent=answer.intent,
			score=answer.score,
			route=answer.route,
			first_turn=first_turn,
			transfer_department=department,
			transfer_by=("agent" if answer.route == "agent" else "router") if department else None,
			unclear=bool(answer.data.get("unclear")),
			first_words_seconds=answer.seconds["first_words"],
			turn_seconds=answer.seconds["total"],
		)

	@classmethod
	def failed(
		cls,
		router: str,
		caller: Caller,
		turn: Turn,
		error: Exception,
		first_turn: bool,
		first_words: float | None,
		seconds: float,
	) -> "TurnRecord":
		"""Return the record of a turn that raised `error` after `seconds`, and `first_words` seconds without words."""
		return cls(
			router=router,
			channel=caller.channel,
			intent=turn.label,
			score=turn.score,
			route=None,
			first_turn=first_turn,
			error_type=type(error).__name__,
			first_words_seconds=None if first_words is None else round(first_words, 3),
			turn_seconds=round(seconds, 3),
		)

	@property
	def is_failed(self) -> bool:
		return self.error_type is not None

	def attributes(self) -> dict[str, str | float | bool]:
		"""Return the span attributes: each set field under its OpenTelemetry key. The ERP's outside-trace allow-list
		(`OUTSIDE_ATTRIBUTES`, erp-app `traces/names.py`) keeps exactly these."""
		return {ATTRIBUTES[name]: value for name, value in self if value is not None}

	def line(self) -> str:
		"""Return the turn's log line: one JSON object, with the same facts."""
		return json.dumps({"event": EVENT, **self.model_dump(), "failed": self.is_failed})
