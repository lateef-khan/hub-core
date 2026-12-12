"""The company's agent: one Agno agent for each set of topics and channel, made at its first turn. Its prompt holds
prompt.md, the channel's rules and its topics' docs, so one model call answers most turns with no doc reads.

The model often writes words before a tool call: a question or an answer that the tool then changes. So each model
response is held until it ends. Only a short filler before a tool is said, once a turn and only on a voice call: a
chat shows that it is typing. The last response's words go out whole, without the `PLAN:` line.
"""

from collections.abc import AsyncIterator

from agno.agent import Agent
from agno.models.base import Model
from agno.run.agent import RunCompletedEvent, RunContentEvent, RunErrorEvent, ToolCallStartedEvent
from agno.workflow import Workflow

from hub_agno.intent.agent_tools import TRANSFER, agent_tools
from hub_agno.intent.plan_line import split_plan
from hub_agno.intent.types.agent_ask import AgentAsk
from hub_agno.intent.types.agent_reply import AgentReply
from hub_agno.intent.types.router_folder import RouterFolder
from hub_agno.intent.types.router_parts import CallMethod, OpenNow

FILLER_CHARACTERS = 60


class CompanyAgent:
	"""The agent's runs go in the router workflow's database, which the AgentOS gives the workflow when it starts:
	`workflow` is that workflow. Each run's session state is the one given, so a transfer of an earlier turn never
	comes back."""

	def __init__(
		self, folder: RouterFolder, model: Model, call: CallMethod, open_now: OpenNow | None
	) -> None:
		self.folder = folder
		self.model = model
		self.call = call
		self.open_now = open_now
		self.workflow: Workflow | None = None
		self.agents: dict[tuple[tuple[str, ...], str], Agent] = {}

	def agent_for(self, topics: tuple[str, ...], channel: str) -> Agent:
		if (topics, channel) not in self.agents:
			config = self.folder.config
			ids = [doc for topic in topics for doc in config.topics[topic].docs] if config.topics else None
			rules = "\n\n".join(
				part for part in (self.folder.prompt, self.folder.channels.get(channel)) if part
			)
			self.agents[(topics, channel)] = Agent(
				model=self.model,
				tools=agent_tools(config, self.call, self.open_now, topics),
				instructions=f"{rules}\n\nTHE DOCS\n{self.folder.docs.bundle(ids)}",
				db=self.workflow.db if self.workflow is not None else None,
				overwrite_db_session_state=True,
			)

		return self.agents[(topics, channel)]

	async def __call__(self, ask: AgentAsk) -> AsyncIterator[str | AgentReply]:
		agent = self.agent_for(ask.topics, ask.caller.channel)
		state = {"caller": ask.caller.model_dump(mode="json")}
		reply, called, filler_said, transfer, failed = "", [], False, None, None
		run = agent.arun(
			message(ask), session_id=ask.session_id, session_state=state, stream=True, stream_events=True
		)

		async for event in run:
			if isinstance(event, ToolCallStartedEvent):
				called.append(event.tool.tool_name if event.tool else "")

				if ask.caller.channel == "voice" and not filler_said and is_filler(reply):
					filler_said = True

					yield reply.strip() + " "

				reply = ""
			elif isinstance(event, RunContentEvent) and isinstance(event.content, str):
				reply += event.content
			elif isinstance(event, RunCompletedEvent):
				transfer = (event.session_state or {}).get(TRANSFER)
			elif isinstance(event, RunErrorEvent):
				failed = event.content

		if failed is not None:
			raise RuntimeError(f"the agent's run failed: {failed}")

		words, plan = split_plan(reply)

		if words:
			yield words

		yield AgentReply(words or None, plan, transfer, tuple(called))


def message(ask: AgentAsk) -> str:
	"""Return what the agent reads for one turn: the call so far, then the caller's words."""
	parts = ["The call so far:\n" + "\n".join(ask.transcript)] if ask.transcript else []

	return "\n\n".join([*parts, f"The caller says: {ask.text}"])


def is_filler(words: str) -> bool:
	"""Return whether the caller may hear these words while a tool runs: one short sentence that asks nothing, such
	as "Let me check that for you."."""
	words = words.strip()

	return (
		0 < len(words) <= FILLER_CHARACTERS
		and "?" not in words
		and ". " not in words
		and "PLAN:" not in words
	)
