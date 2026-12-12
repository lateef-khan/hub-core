"""The agent's tools for one kind of turn: `call_method` for the turn's ERP methods, and `transfer`.

The agent never sees the caller's number: `call_method` fills each argument a method takes from the caller's phone
itself. The ERP's rights for the router's user are the real guard. Each tool reads the caller from the agent run's
session_state, and `transfer` writes the transfer there for the router to read after the run.
"""

import json
from collections.abc import Callable

from agno.run.base import RunContext

from hub_agno.intent.check import AGENT_TOOLS
from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent_config import IntentConfig
from hub_agno.intent.types.method_error import MethodError
from hub_agno.intent.types.router_parts import CallMethod, OpenNow

TRANSFER = "transfer"
ArgValue = str | int | float | bool | None


def departments(config: IntentConfig) -> set[str]:
	"""Return every department intents.yaml names."""
	named = {intent.department for intent in config.intents.values() if intent.department}

	return named | {rule.department for rule in config.transfer_words} | {config.transfer_default}


def phone_args(config: IntentConfig) -> dict[str, set[str]]:
	"""Return each method the router may call, with the arguments it fills from the caller's phone."""
	methods = {
		intent.call: {name for name, source in intent.args.items() if source == "caller.phone"}
		for intent in config.intents.values()
		if intent.call
	}

	return methods | {method: set(names) for method, names in config.agent_methods.items()}


def agent_tools(
	config: IntentConfig, call: CallMethod, open_now: OpenNow | None, topics: tuple[str, ...]
) -> list[Callable]:
	"""Return the tools of a turn on `topics`: only their methods and tools. With no topics in intents.yaml, every
	method and tool."""
	methods = phone_args(config)
	tools = set(AGENT_TOOLS)

	if config.topics:
		chosen = [config.topics[topic] for topic in topics]
		allowed = {method for topic in chosen for method in topic.methods}
		methods = {method: names for method, names in methods.items() if method in allowed}
		tools = {tool for topic in chosen for tool in topic.tools}

	async def call_method(method: str, args: dict[str, ArgValue], run_context: RunContext) -> str:
		"""Call one of the company's ERP methods by its full name, with its args. Leave out the caller's phone: it is
		filled in for you. Answers the method's JSON. {"ask": "<value>"} means: ask the caller for that value, then
		call again with it added."""
		if method not in methods:
			return json.dumps({"error": f"no such method; use one of {sorted(methods)}"})

		phone = Caller.from_state(run_context.session_state).phone

		try:
			return json.dumps(await call(method, {**(args or {}), **dict.fromkeys(methods[method], phone)}))
		except MethodError:
			return json.dumps({"error": "the lookup failed; offer the caller a person"})

	async def transfer(department: str, note: str, run_context: RunContext) -> str:
		"""Put the caller through to a department, by its name. `note` is the private note for the person who takes
		the call: what the caller wants, the machine, the problem, what they tried. Call it only when your reply tells
		the caller you are connecting them, never in a turn where you ask the caller a question."""
		caller = Caller.from_state(run_context.session_state)
		known = departments(config) | ({caller.queue} if caller.queue else set())

		if department not in known:
			return f"Nobody is put through: {department!r} is not a department. Use one of: {', '.join(sorted(known))}."

		if not note.strip():
			return "Nobody is put through: the note is empty. Write the note, then call transfer again."

		if department == config.transfer_default and caller.queue:
			department = caller.queue

		run_context.session_state[TRANSFER] = {
			"action": "transfer",
			"department": department,
			"note": note.strip(),
		}

		if open_now is not None and not await open_now(department):
			return "The team is closed now. Say nothing more: the caller is asked whether to transfer anyway."

		return (
			"The transfer is set. Tell the caller, in one short sentence, that you are connecting them now."
		)

	return ([call_method] if methods else []) + ([transfer] if TRANSFER in tools else [])
