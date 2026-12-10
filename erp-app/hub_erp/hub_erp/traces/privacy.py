"""Keeps personal data out of the items of a job run or an API call, and out of the spans the stack's programs send
(outside.py). Both become day files that go to a bucket and to a browser, so this is a rule in code, not a review habit.

- An item name given to `record_item` must be on the allow-list (names.py, or an app's hook). An unknown name records no
  item.
- An attribute passes only when its key is on the allow-list for every item or for the item's name. An outside span's
  also passes when it is on `OUTSIDE_ATTRIBUTES`.
- A value is a text, a number or a yes/no. A text is cut to 128 characters, and a text that holds an email address is
  dropped.
- An outside span's name is cleaned as a value; one that is refused becomes `UNNAMED_SPAN`. Its resource keeps only
  `service.*`, `telemetry.sdk.*` and `deployment.environment.name`. Its events are only `exception` events, with only
  their `exception.type`. Its status keeps no message, and its links only their ids (outside.py).
"""

import logging
import re

import frappe
from pydantic import ValidationError

from hub_erp.traces.names import (
	ATTRIBUTES,
	DEPLOYMENT_ENVIRONMENT_NAME,
	EVERY_SPAN,
	EXCEPTION_EVENT,
	EXCEPTION_TYPE,
	HOOK,
	OLD_HOOK,
	OUTSIDE_ATTRIBUTES,
	OUTSIDE_RESOURCE_PREFIXES,
)
from hub_erp.traces.types.span_attributes import SPAN_ATTRIBUTES_HOOK

MAX_TEXT = 128
EMAIL = re.compile(r"[^\s@]@[^\s@]")
UNNAMED_SPAN = "unnamed span"

logger = logging.getLogger(__name__)

type Value = str | bool | int | float


def allow_list() -> dict[str, frozenset[str]]:
	"""Hub Core's allow-list with every app's `hub_erp_span_attributes` added."""
	merged = {name: set(keys) for name, keys in ATTRIBUTES.items()}

	for name, keys in _hooked().items():
		merged.setdefault(name, set()).update(keys)

	return {name: frozenset(keys) for name, keys in merged.items()}


def known_name(name: str, allowed: dict[str, frozenset[str]]) -> bool:
	"""Whether an item given to `record_item` may have this name."""
	return name != EVERY_SPAN and name in allowed and clean_value(name) == name


def clean(name: str, attributes: dict[str, object], allowed: dict[str, frozenset[str]]) -> dict[str, Value]:
	"""The attributes an item of this name may carry, with their values cleaned. Every other one is dropped."""
	return _kept(attributes, allowed.get(EVERY_SPAN, frozenset()) | allowed.get(name, frozenset()))


def clean_outside(
	name: str, attributes: dict[str, object], allowed: dict[str, frozenset[str]]
) -> dict[str, Value]:
	"""The attributes an outside span of this name may carry: those of `OUTSIDE_ATTRIBUTES`, and those an app's hook
	allows for every span or for this name."""
	return _kept(
		attributes,
		OUTSIDE_ATTRIBUTES | allowed.get(EVERY_SPAN, frozenset()) | allowed.get(name, frozenset()),
	)


def clean_resource(attributes: dict[str, object]) -> dict[str, Value]:
	"""The resource attributes an outside span keeps."""
	keys = {
		key
		for key in attributes
		if key == DEPLOYMENT_ENVIRONMENT_NAME or key.startswith(OUTSIDE_RESOURCE_PREFIXES)
	}
	return _kept(attributes, keys)


def span_name(name: str) -> str:
	"""An outside span's name, cleaned as a value."""
	return clean_value(name) or UNNAMED_SPAN


def clean_event(name: str, attributes: dict[str, object]) -> dict[str, Value] | None:
	"""The attributes an outside span's event keeps, or None when the event is dropped."""
	if name != EXCEPTION_EVENT:
		return None
	return _kept(attributes, frozenset({EXCEPTION_TYPE}))


def clean_value(value: object) -> Value | None:
	"""A text cut to 128 characters, a number or a yes/no as it is; `None` for any other value or an email address."""
	if isinstance(value, bool | int | float):
		return value

	if not isinstance(value, str) or EMAIL.search(value):
		return None

	return value[:MAX_TEXT]


def _kept(attributes: dict[str, object], keys: frozenset[str] | set[str]) -> dict[str, Value]:
	kept = {}

	for key, value in attributes.items():
		cleaned = clean_value(value)
		if key in keys and cleaned is not None:
			kept[key] = cleaned

	return kept


def _hooked() -> dict[str, list[str]]:
	merged: dict[str, list[str]] = {}

	for key in (HOOK, OLD_HOOK):
		for name, keys in _hook(key).items():
			merged.setdefault(name, []).extend(keys)

	return merged


def _hook(key: str) -> dict[str, list[str]]:
	try:
		return SPAN_ATTRIBUTES_HOOK.validate_python(frappe.get_hooks(key) or {})
	except ValidationError:
		logger.warning(
			"An app's %s is not a dict of span names to lists of attribute keys; it is ignored", key
		)
		return {}
