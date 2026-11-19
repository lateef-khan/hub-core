# License: MIT

from hub_erp.geolocation.types.service_answer import ServiceAnswer


class HereAddress(ServiceAnswer):
	"""The address of a HERE item. HERE names the country with 3 letters (`countryCode`), so only its name is read."""

	label: str = ""
	houseNumber: str = ""
	street: str = ""
	city: str = ""
	county: str = ""
	state: str = ""
	stateCode: str = ""
	postalCode: str = ""
	countryName: str = ""
