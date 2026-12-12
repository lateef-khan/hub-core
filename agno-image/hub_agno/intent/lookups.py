"""The ERP calls of a turn: an intent's method and a slot's check. The turn and an early lookup share them, so a
lookup started while the caller speaks is the same call the turn would make."""

from typing import Any

from hub_agno.intent.types.caller import Caller
from hub_agno.intent.types.intent import Intent
from hub_agno.intent.types.method_error import MethodError
from hub_agno.intent.types.router_parts import RouterParts

NOTE = "note"


def method_args(intent: Intent, slots: dict[str, str], caller: Caller, text: str) -> dict[str, Any]:
	"""Return the method's arguments, each from a slot, the caller's phone or the caller's words."""
	sources = {"caller.phone": caller.phone, "text": text}

	return {
		name: sources.get(source, slots.get(source.removeprefix("slot.")))
		for name, source in intent.args.items()
	}


def lookup_values(intent: Intent, slots: dict[str, str], text: str) -> dict[str, str]:
	"""Return what a kept lookup is kept under: its slots, and the words when the method reads them."""
	return {**slots, "text": text} if "text" in intent.args.values() else slots


def check_name(label: str, slot: str) -> str:
	return f"check:{label}:{slot}"


async def check(parts: RouterParts, method: str, value: str) -> bool:
	"""Return whether a slot's value is real. A check that fails counts as found, so the router asks as it would with
	no check."""
	try:
		return bool((await parts.call_method(method, {"value": value})).get("found", True))
	except MethodError:
		return True


async def is_real(parts: RouterParts, call: str, caller: Caller, label: str, slot: str, value: str) -> bool:
	"""Return whether the slot's value is real, from the check started early or a check now. A slot with no check is
	real."""
	method = parts.config.intents[label].slots[slot].check

	if method is None:
		return True

	kept, found = await parts.prefetch.take(call, caller, check_name(label, slot), {"value": value})

	return found if kept else await check(parts, method, value)


def other_checks(parts: RouterParts, text: str, winner: str) -> list[tuple[str, str, str, str]]:
	"""Return the other intents' signal slots in the words that have a check: (intent, slot, value, method)."""
	found = []

	for label, intent in parts.config.intents.items():
		if label == winner:
			continue

		for slot, value in intent.find_slots(text).items():
			if slot in intent.signals and (method := intent.slots[slot].check):
				found.append((label, slot, value, method))

	return found


def note_values(words: list[str], department: str) -> dict[str, str]:
	return {"text": words[0], "department": department}


async def note_for(parts: RouterParts, call: str, caller: Caller, words: list[str], department: str) -> str:
	"""Return the transfer's note. A call's first sentence reuses the note started while the caller spoke."""
	if len(words) == 1:
		kept, note = await parts.prefetch.take(call, caller, NOTE, note_values(words, department))

		if kept:
			return note

	return await parts.note(words, department)
