from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from hub_agno.intent.prefetch import Prefetch
from hub_agno.intent.telemetry import TurnTelemetry
from hub_agno.intent.templates import Templates
from hub_agno.intent.types.agent_ask import AgentAsk
from hub_agno.intent.types.agent_reply import AgentReply
from hub_agno.intent.types.intent_config import IntentConfig
from hub_agno.intent.types.router_folder import Facts
from hub_agno.intent.types.score import Score

CallMethod = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]
AgentTurn = Callable[[AgentAsk], AsyncGenerator[str | AgentReply]]
WriteNote = Callable[[list[str], str], Awaitable[str]]
OpenNow = Callable[[str], Awaitable[bool]]


@dataclass(frozen=True)
class RouterParts:
	"""What the router's steps use.

	`call_method` runs an ERP method and raises MethodError when it fails. `agent` yields the words the caller may hear
	while it works, then its AgentReply. `note` writes the private note of a transfer from the caller's words and the
	department. `open_now` says whether a department takes a transfer now; None: transfers never check the hours.
	`yes_no` reads the answer to a yes or no question; None: the intent model's own `yes` and `no` labels.
	`telemetry` reports each turn as a span and a log line.
	"""

	config: IntentConfig
	classify: Callable[[str], Score]
	templates: Templates
	facts: Facts
	call_method: CallMethod
	agent: AgentTurn
	note: WriteNote
	prefetch: Prefetch
	open_now: OpenNow | None = None
	yes_no: Callable[[str], Score] | None = None
	telemetry: TurnTelemetry = field(default_factory=TurnTelemetry)
