# License: MIT
"""The service history of a unit: every event that concerns its Serial No, newest first.

Each kind of event is a **source**, a function named under `hub_erp_service_history` in a `hooks.py`:

	def my_source(serial_no: str) -> list[HistoryEvent]

`hub_erp`'s own hooks name the sources of today (`history_sources.py`: stock movements, coverage, installation,
issues, warranty claims and maintenance visits), in the order a unit's life goes. A later part of the service side, such as Task visits or an
RMA, or a company app, adds its own function under the same key, where it belongs in that order. A source reads with the user's rights
(`frappe.get_list`, and `frappe.has_permission` before a read), so a user sees only what they may open.
"""

from frappe.utils import getdate

from hub_erp.service.types.history_event import HistoryEvent
from hub_erp.shared.company_hooks import hook_functions

HOOK_KEY = "hub_erp_service_history"


def events_for(serial_no: str) -> list[HistoryEvent]:
	"""Every source's events for the unit, newest day first. Within a day the later source comes first: sources
	are listed in the order a unit's life goes (stock, coverage, installation, issues, claims, visits), and a
	source gives its own events oldest first."""
	events = [event for source in hook_functions(HOOK_KEY) for event in source(serial_no)]
	events.reverse()
	return sorted(events, key=lambda event: getdate(event.when), reverse=True)
