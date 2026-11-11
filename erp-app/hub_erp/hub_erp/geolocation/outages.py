# License: MIT
"""A service that does not answer is passed over for DOWN_SECONDS, so a person typing does not wait for it on every key,
and the admins (System Managers) get one alert in Frappe's notifications for the outage, not one per call. The alert
comes again only after the service has answered once more, or a day later if it never does."""

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import escape_html
from frappe.utils.user import get_users_with_role

from hub_erp.geolocation.types.service_error import ServiceError

DOWN_SECONDS = 10 * 60
ALERTED_SECONDS = 24 * 3600
DOWN = "hub_erp_address_service_down"
ALERTED = "hub_erp_address_service_alerted"
SETTINGS = "Geolocation Settings"
ADMIN_ROLE = "System Manager"


def is_down(name: str) -> bool:
	return bool(frappe.cache.get_value(f"{DOWN}:{name}", expires=True))


def went_down(name: str, error: ServiceError, standby: str) -> None:
	"""Marks `name` down and, the first time in this outage, tells the admins; `standby` is the service asked next."""
	frappe.cache.set_value(f"{DOWN}:{name}", 1, expires_in_sec=DOWN_SECONDS)

	# Set only when not set yet (Redis SET NX), so two calls failing at once send one alert.
	first = frappe.cache.set(frappe.cache.make_key(f"{ALERTED}:{name}"), 1, ex=ALERTED_SECONDS, nx=True)
	if not first:
		return

	message = alert_text(name, error, standby)
	frappe.logger("hub_erp.geolocation").warning(f"{message} ({error})")
	enqueue_create_notification(
		get_users_with_role(ADMIN_ROLE),
		{
			"type": "Alert",
			"document_type": SETTINGS,
			"document_name": SETTINGS,
			"subject": message,
			"email_content": f"{message}<br>{escape_html(str(error))}",
		},
	)


def answered(name: str) -> None:
	"""`name` answered: the next outage gets its own alert."""
	frappe.cache.delete_value(f"{ALERTED}:{name}")


def alert_text(name: str, error: ServiceError, standby: str) -> str:
	trouble = (
		_("{0} is out of credit.").format(name)
		if error.out_of_credit
		else _("{0} is not answering.").format(name)
	)
	if standby:
		return f"{trouble} {_('{0} is in use.').format(standby)}"

	return (
		f"{trouble} {_('No other address service is left, so address boxes are plain text boxes for now.')}"
	)
