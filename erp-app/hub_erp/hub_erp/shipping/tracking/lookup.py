# License: MIT
"""The live status of a tracking number, asked of a provider each time a person or an agent looks (nothing is saved on a
document), so each open of the card and each Refresh asks again (docs/erp-app/tracking/index.md, "Asked live")."""

import frappe
from frappe import _
from frappe.utils import now_datetime

from hub_erp.shipping.tracking import carriers, registry
from hub_erp.shipping.tracking.provider import TrackingProvider
from hub_erp.shipping.tracking.types.carrier import Carrier
from hub_erp.shipping.tracking.types.failure_code import FailureCode
from hub_erp.shipping.tracking.types.tracking import Failure, Tracking
from hub_erp.shipping.tracking.types.tracking_error import TrackingError


def track(number: str, carrier_text: str | None = None) -> Tracking:
	"""The status of `number`: from the provider set up for its carrier, else the carrier's link only. A provider that
	fails gives an answer with `failure` and the link, never an exception."""
	carrier = carriers.choose(number, carrier_text)
	provider = registry.provider_for(carrier)
	if not provider:
		return _finished(Tracking(tracking_number=number), carrier, None)

	return _ask(provider, number, carrier)


def _ask(provider: TrackingProvider, number: str, carrier: Carrier | None) -> Tracking:
	try:
		found = provider.track(number, carrier)
	except TrackingError as error:
		found = Tracking(tracking_number=number, failure=Failure(code=error.code, message=str(error)))
	except Exception:  # noqa: BLE001 - see the comment below
		# A provider's own bug: the admins get the traceback in the Error Log, the person a plain sentence.
		frappe.log_error(title=f"Tracking: {provider.name} failed")
		found = Tracking(
			tracking_number=number,
			failure=Failure(
				code=FailureCode.BAD_ANSWER,
				message=_("{0} gave an answer Hub Core could not read.").format(provider.name),
			),
		)

	return _finished(found, carriers.by_key(found.carrier) or carrier, provider.name)


def _finished(found: Tracking, carrier: Carrier | None, provider: str | None) -> Tracking:
	"""`found` with what Hub Core adds: the carrier and its link, the provider, the last update and the time."""
	return found.model_copy(
		update={
			"carrier": carrier.key if carrier else found.carrier,
			"carrier_name": carrier.name if carrier else found.carrier_name,
			"link": carrier.link(found.tracking_number) if carrier else found.link,
			"provider": provider,
			"last_update": found.last_update or (found.events[0] if found.events else None),
			"checked_at": now_datetime().strftime("%Y-%m-%d %H:%M:%S") if provider else None,
		}
	)
