# License: MIT

from dataclasses import dataclass, field, fields
from typing import Any

MACHINE = "machine"
ITEM = "item"
LINE = "line"
ALTERNATIVE = "alternative"
PLACEHOLDER = "placeholder"

# What a compare says about a line.
ADDED = "added"
REMOVED = "removed"
CHANGED = "changed"
# The count of the lines that are the same in both BOMs.
UNCHANGED = "unchanged"


@dataclass(frozen=True)
class Row:
	"""One row of the grid.

	`key` is stable for the row's place in the tree, so the browser can keep a row open or ticked after a
	refresh: `item:<item>` (a machine or an item listed at the top), `bom:<BOM>/line:<BOM Item>` (a BOM line;
	a line under a sub-BOM starts with its parent's key), `alt:<parent key>/<item>` (an alternative), and
	`placeholder:<parent key>` (the "Loading..." row under a node whose children are not sent yet).
	"""

	key: str
	kind: str
	indent: int
	item_code: str
	parent_key: str = ""
	item_name: str = ""
	# The BOM line's quantity (multiplied down through sub-BOMs), in `uom`. Blank on rows that are not lines.
	qty: float | None = None
	# The same quantity in `stock_uom`: what the line's sub-BOM is scaled by.
	stock_qty: float | None = None
	item_group: str = ""
	# The line's own UOM; the Item's stock UOM on other rows.
	uom: str = ""
	stock_uom: str = ""
	brand: str = ""
	stock: float = 0.0
	reserved: float = 0.0
	back_order: float = 0.0
	available: float = 0.0
	on_order: float = 0.0
	alternatives: int = 0
	# The part's alternatives that have stock no customer is promised (Available above 0), as
	# `{item_code, item_name, stock_uom, available}`, the most available first. A disabled alternative is never one.
	# Empty on an alternative's own row. The grid and the Picked tray hint at them when the part itself is short.
	alternatives_in_stock: list[dict[str, Any]] = field(default_factory=list)
	# The files attached to the Item: how many, and the first few (`items.ATTACHMENT_PREVIEW`) as `{url, name, image}`
	# (`image`: the file is a picture, and `url` is a small one of it when the site made one).
	attachment_count: int = 0
	attachments: list[dict[str, Any]] = field(default_factory=list)
	# Whether `children` has rows under this one: a machine, a line with a sub-BOM, or a part with alternatives.
	has_children: bool = False
	# Set on a row of a page that holds the matching rows below each top line, when rows below it are in the page:
	# its sub-BOM is open already, so it opens only to its part's alternatives (`get_children(alternatives_only=1)`).
	alternatives_only: bool = False
	# On a line, its sub-BOM. On a machine, its default BOM. This is the BOM that opens under the row.
	bom: str = ""
	# Whether `bom` has a drawing (an Exploded View with a PDF) the user may read.
	drawing: bool = False
	# The BOM Item row a line is, and the BOM it is in.
	bom_item: str = ""
	line_bom: str = ""
	allow_alternative_item: bool = False
	# The values of the BOM Item fields that are "In List View" (such as Dyaco No.), by field name.
	line_values: dict[str, Any] = field(default_factory=dict)
	# The values of the money columns (`prices.py`), by column id. A part with no price in a column is not in it.
	prices: dict[str, float] = field(default_factory=dict)
	# In a compare: ADDED (only in the chosen BOM), REMOVED (only in the BOM compared with, so the row shows that
	# BOM's line) or CHANGED. Blank for a line that did not change, and when nothing is compared.
	change: str = ""
	# On a CHANGED line: the value each changed field had in the BOM compared with, by column name.
	previous: dict[str, Any] = field(default_factory=dict)

	def to_dict(self) -> dict:
		"""The row as the API sends it, with the money columns as fields. The row's own fields win over a BOM Item field
		of the same name."""
		own = {f.name: getattr(self, f.name) for f in fields(self) if f.name not in ("line_values", "prices")}
		return {**self.line_values, **own, **self.prices}
