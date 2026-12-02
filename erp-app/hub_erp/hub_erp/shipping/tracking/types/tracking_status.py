# License: MIT

from enum import StrEnum


class TrackingStatus(StrEnum):
	"""The one status every provider's answer is mapped onto (docs/erp-app/tracking/answer.md)."""

	PRE_TRANSIT = "pre_transit"
	IN_TRANSIT = "in_transit"
	OUT_FOR_DELIVERY = "out_for_delivery"
	DELIVERED = "delivered"
	EXCEPTION = "exception"
	RETURNED = "returned"
	UNKNOWN = "unknown"
