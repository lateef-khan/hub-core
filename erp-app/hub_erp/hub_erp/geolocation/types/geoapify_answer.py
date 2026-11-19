# License: MIT

from hub_erp.geolocation.types.geoapify_result import GeoapifyResult
from hub_erp.geolocation.types.service_answer import ServiceAnswer


class GeoapifyAnswer(ServiceAnswer):
	"""Geoapify's answer with `format=json`: its results, best first."""

	results: list[GeoapifyResult] = []
