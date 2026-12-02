# License: MIT

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ShipmentLine(BaseModel):
	"""One line of a Shipment: how much of one Sales Order line shipped (docs/erp-app/fulfillment-points.md, "Shipped: the way
	back in"). A caller with no order line names the item."""

	model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

	# The Sales Order Item's name: the ERP's `so_detail` on a Delivery Note line.
	so_detail: str | None = Field(default=None, min_length=1)
	item_code: str | None = Field(default=None, min_length=1)
	# In the order line's unit (its UOM), as the order has it.
	qty: float = Field(gt=0)

	@model_validator(mode="after")
	def names_a_line(self):
		if not (self.so_detail or self.item_code):
			raise ValueError("A shipment line needs so_detail or item_code.")

		return self
