# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class PathStep:
	"""One step of the Case path bar. `state` is `done`, `next` (the one to do now), `todo` (after it), `optional` (a step
	nobody has started and the case may not need) or `hidden` (the caller may not read its records). `action` names what the
	person does on a `next` step; `record` is the document the step stands for."""

	key: str
	state: str
	doctype: str | None = None
	name: str | None = None
	action: str | None = None
