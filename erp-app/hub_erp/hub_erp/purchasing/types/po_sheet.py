# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class PoLine:
	"""One Purchase Order line, as the supplier's Excel shows it. There is no rate and no amount: the
	price stays inside ERPNext."""

	item_code: str
	supplier_part_no: str
	supplier_part_name: str
	item_name: str
	qty: float
	uom: str
	required_by: date | None


@dataclass(frozen=True)
class PoSheet:
	"""What the supplier's Excel says about one Purchase Order."""

	po: str
	po_date: date | None
	supplier: str
	lines: tuple[PoLine, ...]
