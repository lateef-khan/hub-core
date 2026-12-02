# License: MIT
"""Track a parcel: `track` gives the live status of a tracking number, for the Tracking card on the Delivery Note
(public/js/delivery_note_tracking.js) and for an AI agent through the ERP's MCP tool `call_method`
(docs/erp-app/tracking/index.md, docs/erp-app/tracking/agents.md).

Who may ask: a role with the custom right `tracking_lookup` on Delivery Note, or a person who may read Delivery Note. An
AI agent's user needs `tracking_lookup` itself, so unticking it in Role Permission Manager stops the agent even when its
role reads Delivery Notes. The right reads no Delivery Note: the answer holds only the parcel's status and the carrier.
"""

import frappe
from frappe import _
from pydantic import ValidationError

from hub_erp.ai_agents.identity import agent_of
from hub_erp.shipping.tracking import lookup
from hub_erp.shipping.tracking.types.track_request import TrackRequest

DELIVERY_NOTE = "Delivery Note"
TRACKING_LOOKUP = "tracking_lookup"


@frappe.whitelist(methods=["GET"])
def track(tracking_number: str, carrier: str | None = None, fresh: str | int | bool | None = None) -> dict:
	"""The status of a tracking number: `status` (pre_transit, in_transit, out_for_delivery, delivered, exception,
	returned or unknown), `estimated_delivery`, `last_update` and `events` (newest first; each `time`, `place`,
	`description`), the carrier's public `link`, and `failure` (`code`, `message`) when the provider could not answer.
	`carrier` is a carrier or a Transporter; blank, it is found from the Delivery Note or the number. `fresh` (`1` or
	`true`) asks the provider again when the kept answer is a minute old. The request reads it, as it comes as text in a
	GET."""
	if not may_track():
		raise frappe.PermissionError(
			_("Tracking a parcel needs the {0} right on {1}, or Read on it.").format(
				TRACKING_LOOKUP, _(DELIVERY_NOTE)
			)
		)

	try:
		request = TrackRequest(
			tracking_number=tracking_number or "", carrier=carrier, fresh=False if fresh is None else fresh
		)
	except ValidationError:
		frappe.throw(
			_("A tracking number is letters and digits, up to 140 of them."), title=_("Not a tracking number")
		)

	return lookup.track(request.tracking_number, request.carrier, request.fresh).model_dump(mode="json")


def may_track() -> bool:
	if frappe.has_permission(DELIVERY_NOTE, TRACKING_LOOKUP):
		return True

	if agent_of(frappe.session.user):
		return False

	return bool(frappe.has_permission(DELIVERY_NOTE, "read"))
