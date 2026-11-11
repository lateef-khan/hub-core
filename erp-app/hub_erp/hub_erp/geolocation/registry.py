# License: MIT
"""The address services an installed app lists in its hooks.py, so Hub ERP knows none of them by name, and the order
Geolocation Settings asks them in:

	hub_erp_address_services = {"Geoapify": "hub_erp.geolocation.providers.geoapify.Geoapify"}

A service is an `AddressService` subclass built with `ServiceSettings`. It may suggest, geocode, or both (service.py).

`ask_in_order` is the one place that picks the service, for suggestions and for geocoding alike: the first service in
the Address services table that does the job is asked; one that does not answer (no credit, a refused key, no network)
is marked down for a while and the next one is asked (outages.py).
"""

from collections.abc import Callable
from typing import TypeVar

import frappe
from frappe import _

from hub_erp.geolocation import outages
from hub_erp.geolocation.service import AddressService
from hub_erp.geolocation.settings import read_settings
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.geolocation.types.service_settings import ServiceSettings

HOOK = "hub_erp_address_services"

Answer = TypeVar("Answer")


def service_names() -> list[str]:
	"""The names the Address services table offers."""
	return sorted(frappe.get_hooks(HOOK))


def service_class(name: str) -> type[AddressService] | None:
	"""The class listed under `name`; None for a name no installed app lists."""
	paths = frappe.get_hooks(HOOK).get(name)

	# An app that lists a name another app also lists comes later, and the last one wins, as Frappe's hooks do.
	return frappe.get_attr(paths[-1]) if paths else None


def attribution_of(name: str) -> tuple[str, str]:
	"""The credit line the service listed under `name` asks for, and its link; blank for a name no app lists."""
	found = service_class(name)

	return (found.attribution, found.attribution_url) if found else ("", "")


def build(name: str, settings: ServiceSettings) -> AddressService:
	found = service_class(name)
	if not found:
		raise ServiceError(_("{0} is not an address service an installed app lists.").format(name))

	return found(settings)


def in_order(job: str) -> list[tuple[str, AddressService]]:
	"""The services of the Address services table that do `job`, in the table's order, built."""
	return [
		(name, build(name, settings))
		for name, settings in read_settings().services
		if (found := service_class(name)) and found.does(job)
	]


def ask_in_order(job: str, ask: Callable[[AddressService], Answer]) -> tuple[str, Answer]:
	"""The name of the first service that answers, and its answer. A service marked down is passed over until its time
	is up. Raises `ServiceError` when no service answers."""
	services = in_order(job)
	if not services:
		raise ServiceError(_("No address service is set in Geolocation Settings."))

	for index, (name, service) in enumerate(services):
		if outages.is_down(name):
			continue

		try:
			answer = ask(service)
		except ServiceError as error:
			standby = next(
				(other for other, _service in services[index + 1 :] if not outages.is_down(other)), ""
			)
			outages.went_down(name, error, standby)
			continue

		outages.answered(name)
		return name, answer

	raise ServiceError(_("No address service answered."))
