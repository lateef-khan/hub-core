# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class ScanPlug:
	"""The server side of a plug of the part scan (`public/js/part_scan.js` has the same values): the document, its lines
	table, the field a scan counts into and the field it may not go past (both in stock units)."""

	doctype: str
	lines: str
	count: str
	target: str
