"""The private note a transfer carries to the person who takes the call. The hub program's phone refuses a transfer
with no note (docs/rust/phone.md), so every transfer has one: what the caller said, so the person starts where the
call left off."""

import asyncio

from agno.agent import Agent
from agno.models.base import Model
from agno.run.base import RunStatus

NOTE_SECONDS = 8.0
INSTRUCTIONS = """You write a private note for the {department} team member who takes this call or chat next.
In 2 to 5 short lines: what the caller wants; the machine or product (brand, model, serial) if they said it; the
problem and any error code; what they already tried. Use only what the caller said. Never add a fix, a cause or a
guess. Plain text, no Markdown."""


async def plain_note(words: list[str], department: str) -> str:
	"""Return the note with no LLM: the caller's own words."""
	return "Caller said: " + " / ".join(word.strip() for word in words if word.strip())


class LlmNote:
	"""The note an LLM writes. A note never stops a transfer: a model that fails, answers nothing or takes over
	NOTE_SECONDS gives the plain note."""

	def __init__(self, model: Model, seconds: float = NOTE_SECONDS) -> None:
		self.model = model
		self.seconds = seconds

	async def __call__(self, words: list[str], department: str) -> str:
		agent = Agent(model=self.model, instructions=INSTRUCTIONS.format(department=department))

		try:
			async with asyncio.timeout(self.seconds):
				answer = await agent.arun("The caller said:\n" + "\n".join(words))
		except Exception:
			answer = None

		text = answer.content if answer is not None and answer.status == RunStatus.completed else None

		return text.strip() if isinstance(text, str) and text.strip() else await plain_note(words, department)
