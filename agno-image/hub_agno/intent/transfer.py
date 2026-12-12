"""Where a transfer goes. A reason in the call's words wins, then the intent's own department, then the topic the
caller named; with none, the queue the caller already picked, and with no queue the folder's `transfer_default`."""

import re

from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent_config import IntentConfig

TOPIC_MIN = 0.1


def fallback(config: IntentConfig, caller: Caller) -> str:
	"""Return the department when nothing in the call picks one."""
	return caller.queue or config.transfer_default


def transfer_to(
	config: IntentConfig, label: str, ranked: tuple[tuple[str, float], ...], words: str, caller: Caller
) -> dict[str, str | None]:
	"""Return the transfer for intent `label`: the first `transfer_words` rule the words match, else the intent's own
	department, else the best other intent with a department that scores TOPIC_MIN or more, else the fallback."""
	for rule in config.transfer_words:
		if re.search(rule.match, words, re.IGNORECASE):
			return {"action": "transfer", "department": rule.department, "topic": None}

	if department := config.intents[label].department:
		return {"action": "transfer", "department": department, "topic": label}

	for other, score in ranked:
		intent = config.intents.get(other)

		if other != label and intent is not None and intent.department and score >= TOPIC_MIN:
			return {"action": "transfer", "department": intent.department, "topic": other}

	return {"action": "transfer", "department": fallback(config, caller), "topic": None}
