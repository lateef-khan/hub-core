"""The check of a company's intent router folder, so a wrong folder fails the build, not a live call.

Each problem is one line that names the file and the fix. The agent holds its turn's docs in its prompt, so each
kind of agent turn may have at most BUNDLE_WORDS words of docs: about 8,000 tokens, which kept one model call near
3 seconds.
"""

from typing import get_args

import jinja2

from hub_agno.intent.classifier import NO, YES
from hub_agno.intent.templates import Templates
from hub_agno.intent.types.intent import Intent
from hub_agno.intent.types.intent_config import IntentConfig
from hub_agno.intent.types.router_folder import RouterFolder
from hub_agno.intent.types.router_models import RouterModels
from hub_agno.intent.types.topic import AgentTool

AGENT_TOOLS = frozenset(get_args(AgentTool))
BUNDLE_WORDS = 6000
OFFICE_HOURS_TEMPLATES = ("closed_ask", "confirm_again", "confirm_no", "transfer_now")
TEMPLATE_VALUES = {
	"did_you_mean": {"topic"},
	"no_match_transfer": {"department"},
	**{key: {"department"} for key in OFFICE_HOURS_TEMPLATES},
}


def problems(folder: RouterFolder, models: RouterModels | None = None) -> list[str]:
	"""Return every problem of the folder, one line each. With no models, their labels are not checked."""
	config, templates = folder.config, folder.templates
	names = templates.names()
	facts = set(folder.facts)
	asks = sorted(name for name, intent in config.intents.items() if intent.ask_from is not None)
	out = []

	if models is not None:
		out += label_problems(config, models)

	if asks and "did_you_mean" not in names:
		out.append(f"{', '.join(asks)} may ask 'did you mean'; there is no did_you_mean.j2")

	if config.office_hours:
		if "default" not in config.office_hours:
			out.append("office_hours has no default")

		for name in OFFICE_HOURS_TEMPLATES:
			if name not in names:
				out.append(f"office_hours is set, so a transfer may ask first; there is no {name}.j2")

	if config.no_match_limit is not None and "no_match_transfer" not in names:
		out.append("no_match_limit is set; there is no no_match_transfer.j2")

	for name, values in TEMPLATE_VALUES.items():
		if name in names:
			out += value_problems(templates, name, facts | values)

	out += topic_problems(folder)

	for name, intent in sorted(config.intents.items()):
		out += intent_problems(name, intent, config, templates, facts)

	return list(dict.fromkeys(out))


def label_problems(config: IntentConfig, models: RouterModels) -> list[str]:
	"""Return a line for each label the model and intents.yaml do not share, and for a missing yes or no."""
	out = []
	labels = set(models.intent.labels)
	named = set(config.intents) | {config.fallback_label}

	for label in sorted(labels - named):
		out.append(f"the model has the label {label!r}, but intents.yaml has no such intent")

	for label in sorted(named - labels):
		out.append(f"intents.yaml has the intent {label!r}, but the model has no such label")

	asks_yes_no = config.office_hours or any(
		intent.ask_from is not None for intent in config.intents.values()
	)

	if asks_yes_no and (models.yes_no is None or not {YES, NO} <= set(models.yes_no.labels)):
		out.append(
			"office_hours or ask_from is set, so the router may ask yes or no; there is no yes_no model with"
			" the labels yes and no"
		)

	return out


def topic_problems(folder: RouterFolder) -> list[str]:
	"""Return a line for each topic's doc or method that does not exist, and for each kind of agent turn whose docs
	are over BUNDLE_WORDS or name a tool the turn does not give."""
	config, docs = folder.config, folder.docs
	router_methods = config.router_methods()
	out = []

	for name, topic in sorted(config.topics.items()):
		for doc in topic.docs:
			if not docs.exists(doc):
				out.append(f"topic {name!r} names the doc {doc!r}, but the docs tree has no such doc")

		for method in topic.methods:
			if method not in router_methods:
				out.append(
					f"topic {name!r} names the method {method!r}; no intent calls it and agent_methods has no such"
					" method"
				)

	turns: dict[str, list[str] | None] = {"every agent turn": None}

	if config.topics:
		turns = {"a turn with no intent": config.turn_topics(config.fallback_label)}
		turns |= {
			f"intent {name!r}": config.turn_topics(name)
			for name, intent in config.intents.items()
			if intent.topics
		}

	for turn, topics in sorted(turns.items()):
		ids = None if topics is None else [doc for topic in topics for doc in config.topics[topic].docs]
		tools = (
			AGENT_TOOLS
			if topics is None
			else {tool for topic in topics for tool in config.topics[topic].tools}
		)

		if (words := len(docs.bundle(ids).split())) > BUNDLE_WORDS:
			out.append(
				f"{turn} gives the agent {words} words of docs, over {BUNDLE_WORDS}: every agent turn would slow down."
				" Give it fewer topics, split a topic, or add an intent so fewer calls fall back"
			)

		for doc in docs.under(ids):
			for tool in doc.tools:
				if tool not in tools:
					out.append(
						f"{turn} gives the agent the doc {doc.id}, which names the tool {tool!r}; the turn's tools are"
						f" {', '.join(sorted(tools)) or 'none'}"
					)

	for doc in docs.under():
		for tool in doc.tools:
			if tool not in AGENT_TOOLS:
				out.append(
					f"the doc {doc.id} names the tool {tool!r}; the agent's tools are {', '.join(sorted(AGENT_TOOLS))}"
				)

	return out


def intent_problems(
	name: str, intent: Intent, config: IntentConfig, templates: Templates, facts: set[str]
) -> list[str]:
	out = []
	names = templates.names()
	asked = intent.asked_slots()
	given = facts | set(intent.slots) | asked | set(intent.gives)

	for slot in sorted(asked):
		if f"ask_{slot}" in names:
			out += value_problems(templates, f"ask_{slot}", given)
		else:
			out.append(
				f"intent {name!r} passes slot.{slot} to its method, which may ask for it; there is no ask_{slot}.j2"
			)

	if intent.answer_at is not None and name not in names:
		out.append(f"intent {name!r} has no template {name}.j2")
	elif intent.answer_at is not None:
		out += value_problems(
			templates, name, given | ({"department", "topic"} if intent.transfer else set())
		)

	if intent.ask_from is not None and (intent.answer_at is None or intent.ask_from >= intent.answer_at):
		out.append(f"intent {name!r}: ask_from must be below answer_at")

	if intent.ask_from is not None and not intent.topic:
		out.append(f"intent {name!r} has ask_from but no topic for did_you_mean.j2")

	if intent.answer_at is not None and intent.prefetch_at > intent.answer_at:
		out.append(f"intent {name!r}: prefetch_at is above answer_at")

	for slot in intent.signals:
		if slot not in intent.slots:
			out.append(f"intent {name!r} has the signal {slot!r}, but no slot of that name")

	if intent.signals and intent.ask_from is None:
		out.append(f"intent {name!r} has signals but no ask_from: a signal asks 'did you mean'")

	for slot_name, slot in sorted(intent.slots.items()):
		if slot.check is not None and slot.check not in config.router_methods():
			out.append(
				f"intent {name!r}: the slot {slot_name!r} checks with {slot.check!r}; no intent calls it and"
				" agent_methods has no such method"
			)

	return out


def value_problems(templates: Templates, name: str, given: set[str]) -> list[str]:
	"""Return a line for each file of the template that does not parse or uses a value nothing gives."""
	out = []

	for file in templates.files(name):
		try:
			used = templates.variables(file)
		except jinja2.TemplateSyntaxError as error:
			out.append(f"template {file} does not parse: {error.message} (line {error.lineno})")
			continue

		for value in sorted(used - given):
			out.append(f"template {file} uses {value!r}, but no fact, slot or method gives it")

	return out
