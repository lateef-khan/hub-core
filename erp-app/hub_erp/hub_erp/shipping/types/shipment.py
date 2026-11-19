# License: MIT

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from hub_erp.shipping.types.shipment_line import ShipmentLine

# ERPNext's Transport Receipt No (`lr_no`) is a Data field of 140 characters.
TRACKING_LENGTH = 140


class Shipment(BaseModel):
	"""These lines of this order shipped: what the shipped step takes (`shipping/shipped.py`), whoever says it, a
	partner, a label program or a file. The table in docs/erp-app/fulfillment-points.md ("Shipped: the way back in") is its
	spec. An unknown field is refused, so a caller's typo is not lost. Boxes are not here yet: the file exchange adds
	them as an optional field."""

	model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

	sales_order: str | None = Field(default=None, min_length=1)
	# A partner send's reference (`partner_send.reference_of`), or the name of the note the caller was given.
	reference: str | None = Field(default=None, min_length=1)
	# Empty: everything on the open note, or the order's whole rest.
	lines: list[ShipmentLine] = []
	carrier: str | None = Field(default=None, max_length=140)
	carrier_service: str | None = Field(default=None, max_length=140)
	tracking_number: str = Field(min_length=1, max_length=TRACKING_LENGTH)
	ship_date: date | None = None
	weight: float | None = Field(default=None, gt=0)
	weight_unit: Literal["kg", "lb"] | None = None
	freight_amount: float | None = Field(default=None, ge=0)

	@model_validator(mode="after")
	def names_the_order(self):
		if not (self.sales_order or self.reference):
			raise ValueError("A shipment needs sales_order or reference.")

		# A weight with no unit could be read as kg when it is lb: the caller says which.
		if self.weight is not None and self.weight_unit is None:
			raise ValueError("A shipment with a weight needs weight_unit (kg or lb).")

		return self
