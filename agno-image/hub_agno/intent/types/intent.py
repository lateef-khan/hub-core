import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.slot import Slot

ARG_SOURCE = re.compile(r"slot\.\w+|caller\.phone|text")


class Intent(BaseModel):
	"""One intent of intents.yaml: what answers it, who may use it, and its thresholds."""

	model_config = ConfigDict(extra="forbid")

	audience: Literal["customer", "staff", "any"] = "any"
	roles: list[str] = Field(default_factory=list, description="ERP roles; a staff caller needs one of them")
	call: str | None = Field(
		None,
		description="the ERP method the answer comes from; none = the template only. The method checks the caller"
		" itself, and answers {'ask': '<slot>'} when it needs one more value",
	)
	args: dict[str, str] = Field(
		default_factory=dict,
		description="the method's argument -> where it comes from: slot.<name>, caller.phone or text (the caller's"
		" words)",
	)
	gives: list[str] = Field(default_factory=list, description="the values the method answers")
	topics: list[str] = Field(
		default_factory=list,
		description="the topics the agent gets when it takes this intent's turn; none: the fallback topics",
	)
	slots: dict[str, Slot] = Field(
		default_factory=dict, description="value name -> a regex, or {pattern, check}"
	)
	prefetch_at: float = Field(0.6, ge=0, le=1)
	answer_at: float | None = Field(
		0.9,
		ge=0,
		le=1,
		description="the lowest score that answers from the template; null = always the agent",
	)
	ask_from: float | None = Field(
		None,
		ge=0,
		le=1,
		description="from this score up to answer_at, first ask did_you_mean.j2; yes answers, no goes on as if"
		" nothing matched",
	)
	topic: str | None = Field(None, description="how did_you_mean.j2 names this intent: 'a service case'")
	signals: list[str] = Field(
		default_factory=list,
		description="slots whose value points to this intent: when another intent wins and finds no value of its"
		" own, ask did you mean this one",
	)
	transfer: bool = Field(False, description="the answer hands the caller to a person")
	person: bool = Field(False, description="a request for a person: it wins over another intent's signal")
	department: str | None = Field(
		None, description="who takes a transfer about this topic; on a transfer intent, where it always goes"
	)
	prefetch_cards: bool = Field(
		False,
		description="at prefetch_at, search the manuals on the words so far; the agent gets what it finds",
	)

	@field_validator("slots", mode="before")
	@classmethod
	def bare_patterns(cls, slots: object) -> object:
		"""Read a bare regex as a slot with no check."""
		if not isinstance(slots, dict):
			return slots

		return {name: {"pattern": slot} if isinstance(slot, str) else slot for name, slot in slots.items()}

	@field_validator("args")
	@classmethod
	def known_sources(cls, args: dict[str, str]) -> dict[str, str]:
		for name, source in args.items():
			if not ARG_SOURCE.fullmatch(source):
				raise ValueError(f"argument {name!r}: {source!r} is not slot.<name>, caller.phone or text")

		return args

	def is_for(self, caller: Caller) -> bool:
		"""Return whether this caller may use the intent. Who may see which record is the ERP method's own check."""
		if self.audience == "staff":
			return caller.audience == "staff" and (
				not self.roles or bool(set(self.roles) & set(caller.roles))
			)

		return self.audience == "any" or caller.audience == "customer"

	def asked_slots(self) -> set[str]:
		"""Return the slots this intent passes to its method, which may ask the caller for any of them."""
		return {source.removeprefix("slot.") for source in self.args.values() if source.startswith("slot.")}

	def find_slots(self, text: str) -> dict[str, str]:
		"""Return the values this intent's slots find in text, such as an order number."""
		found = {name: slot.find(text) for name, slot in self.slots.items()}

		return {name: value for name, value in found.items() if value is not None}
