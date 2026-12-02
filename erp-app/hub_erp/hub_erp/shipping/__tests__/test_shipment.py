# License: MIT
"""The Shipment shape, against its table in docs/erp-app/fulfillment-points.md ("Shipped: the way back in")."""

from datetime import date

import pytest
from pydantic import ValidationError

from hub_erp.shipping.types.shipment import Shipment
from hub_erp.shipping.types.shipment_line import ShipmentLine


def test_a_partners_ship_message_reads_into_the_shape():
	shipment = Shipment.model_validate(
		{
			"reference": " MAT-DN-00001 ",
			"lines": [{"so_detail": "SO-1-line-3", "qty": 2}, {"item_code": "WASHER", "qty": 1.5}],
			"carrier": "UPS",
			"carrier_service": "Ground",
			"tracking_number": "1Z999AA10123456784",
			"ship_date": "2026-11-19",
			"weight": 4.2,
			"weight_unit": "lb",
			"freight_amount": 12.5,
		}
	)

	assert shipment.reference == "MAT-DN-00001"
	assert shipment.sales_order is None
	assert shipment.lines == [
		ShipmentLine(so_detail="SO-1-line-3", qty=2),
		ShipmentLine(item_code="WASHER", qty=1.5),
	]
	assert shipment.ship_date == date(2026, 11, 19)
	assert (shipment.weight, shipment.weight_unit, shipment.freight_amount) == (4.2, "lb", 12.5)


def test_the_order_and_a_tracking_number_are_enough():
	shipment = Shipment(sales_order="SO-1", tracking_number="1Z999")

	assert (shipment.lines, shipment.carrier, shipment.ship_date, shipment.weight) == ([], None, None, None)


@pytest.mark.parametrize(
	"fields",
	[
		# Neither the order nor a reference.
		{"tracking_number": "1Z999"},
		# No tracking number, or a blank one.
		{"sales_order": "SO-1"},
		{"sales_order": "SO-1", "tracking_number": "  "},
		# Longer than the ERP's Transport Receipt No (140 characters).
		{"sales_order": "SO-1", "tracking_number": "1" * 141},
		# A weight with no unit, a unit Hub Core does not know, a weight of 0.
		{"sales_order": "SO-1", "tracking_number": "1Z999", "weight": 4},
		{"sales_order": "SO-1", "tracking_number": "1Z999", "weight": 4, "weight_unit": "oz"},
		{"sales_order": "SO-1", "tracking_number": "1Z999", "weight": 0, "weight_unit": "kg"},
		# A freight amount below 0.
		{"sales_order": "SO-1", "tracking_number": "1Z999", "freight_amount": -1},
		# A field the shape does not have: a typo is refused, not lost.
		{"sales_order": "SO-1", "tracking_number": "1Z999", "tracking_no": "1Z999"},
		# A line with neither an order line nor an item, or with no quantity above 0.
		{"sales_order": "SO-1", "tracking_number": "1Z999", "lines": [{"qty": 1}]},
		{
			"sales_order": "SO-1",
			"tracking_number": "1Z999",
			"lines": [{"so_detail": "SO-1-line-3", "qty": 0}],
		},
		{"sales_order": "SO-1", "tracking_number": "1Z999", "lines": [{"so_detail": "SO-1-line-3"}]},
	],
)
def test_the_shape_refuses_what_its_table_does_not_allow(fields):
	with pytest.raises(ValidationError):
		Shipment.model_validate(fields)
