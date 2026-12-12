from pydantic import BaseModel, ConfigDict, Field, model_validator

from hub_agno.intent.types.intent import Intent
from hub_agno.intent.types.office_hours import OfficeHours
from hub_agno.intent.types.topic import Topic
from hub_agno.intent.types.transfer_words import TransferWords


class IntentConfig(BaseModel):
	"""The company's intents.yaml. Hub Core owns its shape, so an unknown key is refused."""

	model_config = ConfigDict(extra="forbid")

	fallback_label: str = Field("other", description="the model's label for a sentence with no intent")
	no_match_limit: int | None = Field(
		None,
		ge=1,
		description="after this many unclear turns in a row, the next sentence with no intent is put through to a"
		" person with a note. None: never",
	)
	intents: dict[str, Intent]
	topics: dict[str, Topic] = Field(
		default_factory=dict,
		description="each agent turn gets only its topics' docs, tools and methods; none: every turn gets them all",
	)
	fallback_topics: list[str] = Field(
		default_factory=list, description="the topics of a turn with no intent, and of an intent with none"
	)
	transfer_default: str = Field(
		"operator", description="the department when nothing picks one and the caller came in on no queue"
	)
	transfer_words: list[TransferWords] = Field(
		default_factory=list,
		description="checked in order before the topic; the first match picks the department",
	)
	agent_methods: dict[str, list[str]] = Field(
		default_factory=dict,
		description="ERP methods that no intent calls but the router may: method -> its arguments filled from the"
		" caller's phone",
	)
	office_hours: dict[str, OfficeHours] = Field(
		default_factory=dict,
		description="department -> its hours, `default` for the rest. A transfer outside the hours asks first",
	)
	confirm_at: float = Field(
		0.9,
		ge=0,
		le=1,
		description="while a yes or no question is open, the lowest score of yes or no that counts",
	)

	@model_validator(mode="after")
	def topics_exist(self) -> "IntentConfig":
		"""Refuse a topic name that `topics` does not have."""
		named = [
			(f"intent {name}", topic) for name, intent in self.intents.items() for topic in intent.topics
		]
		named += [("fallback_topics", topic) for topic in self.fallback_topics]

		if missing := [
			f"{where} names the topic {topic!r}" for where, topic in named if topic not in self.topics
		]:
			raise ValueError("; ".join(missing) + f"; the topics are {sorted(self.topics)}")

		return self

	def router_methods(self) -> set[str]:
		"""Return the ERP methods the router may call: each intent's `call` and each of `agent_methods`."""
		return {intent.call for intent in self.intents.values() if intent.call} | set(self.agent_methods)

	def turn_topics(self, label: str) -> list[str]:
		"""Return the topics of an agent turn for this label: the `always` ones, then the intent's, else the
		fallback's."""
		intent = self.intents.get(label)
		chosen = intent.topics if intent is not None and intent.topics else self.fallback_topics
		always = [name for name, topic in self.topics.items() if topic.always]

		return always + [topic for topic in chosen if topic not in always]
