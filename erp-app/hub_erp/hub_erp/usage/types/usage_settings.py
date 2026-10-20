# License: MIT

from dataclasses import dataclass

from hub_erp.usage.types.stock_warehouse import StockWarehouse


@dataclass(frozen=True)
class UsageSettings:
	"""What the usage job reads from the purchasing section of Buying Settings."""

	usage_months: int
	cover_months: int
	add_lead_time_demand: bool
	# The Stock Entry Types whose outflows count as usage.
	stock_entry_types: tuple[str, ...]
	# None: the setting is empty, so the usage job does nothing.
	stock_warehouse: StockWarehouse | None
	# True: the job writes the Item Reorder rows (reorder mode "Monthly usage"). False: it leaves them to the user.
	reorder_from_usage: bool = True
