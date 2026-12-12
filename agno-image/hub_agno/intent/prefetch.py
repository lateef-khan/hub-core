"""Lookups started while the caller still speaks, kept for a short time, and reused by the turn's answer.

A lookup is kept for one call and one caller, under a name and the values it read, so a later sentence with a new
value starts a new one, and a lookup started for another caller is never reused. An ERP lookup starts at once. An LLM
lookup waits for `quiet` seconds with no new words, because each partial sentence would start another one.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from hub_agno.intent.types.caller import Caller

KEEP_SECONDS = 30.0
WAIT_SECONDS = 5.0

Key = tuple[str, str, str, tuple[tuple[str, str], ...]]


class Prefetch:
	def __init__(self, keep: float = KEEP_SECONDS, wait: float = WAIT_SECONDS) -> None:
		self.keep = keep
		self.wait = wait
		self.kept: dict[Key, tuple[float, asyncio.Task]] = {}

	def start(
		self,
		call: str,
		caller: Caller,
		name: str,
		values: dict[str, str],
		lookup: Callable[[], Awaitable[Any]],
		quiet: float = 0.0,
	) -> bool:
		"""Start the lookup unless the same one is kept; return whether it started. With `quiet`, it first waits that
		long, and a later start of the same name for the call drops the one still waiting."""
		self.drop_old()
		key = self.key(call, caller, name, values)

		if key in self.kept:
			return False

		if quiet:
			for other in [other for other in self.kept if other[:3] == key[:3]]:
				self.kept.pop(other)[1].cancel()

		self.kept[key] = (time.monotonic() + self.keep, asyncio.ensure_future(after(quiet, lookup)))

		return True

	async def take(self, call: str, caller: Caller, name: str, values: dict[str, str]) -> tuple[bool, Any]:
		"""Return (True, its result) for a kept lookup, waiting for one still running; else (False, None). A lookup that
		failed, or is still running after `wait`, counts as not kept, so the turn runs it again."""
		self.drop_old()
		kept = self.kept.pop(self.key(call, caller, name, values), None)

		if kept is None:
			return False, None

		try:
			return True, await asyncio.wait_for(kept[1], self.wait)
		except Exception:
			return False, None

	def drop_old(self) -> None:
		now = time.monotonic()

		for key in [key for key, (until, _) in self.kept.items() if until <= now]:
			self.kept.pop(key)[1].cancel()

	@staticmethod
	def key(call: str, caller: Caller, name: str, values: dict[str, str]) -> Key:
		return (call, caller.model_dump_json(), name, tuple(sorted(values.items())))


async def after(quiet: float, lookup: Callable[[], Awaitable[Any]]) -> Any:
	if quiet:
		await asyncio.sleep(quiet)

	return await lookup()
