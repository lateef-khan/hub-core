# License: MIT
"""Who is told that an address service went down: the people of the table's `outage_alerts` row (docs/access.md)."""

from unittest import mock

from hub_erp.access import choices
from hub_erp.access.types.role_choice import RoleChoice
from hub_erp.geolocation import outages
from hub_erp.geolocation.__tests__.frappe_cache import FrappeCache
from hub_erp.geolocation.types.failure_kind import FailureKind
from hub_erp.geolocation.types.service_error import ServiceError

USERS = {"Acme IT": ["it@example.com", "ann@example.com"], "System Manager": ["ann@example.com"]}


def test_the_alert_goes_to_each_person_of_the_company_apps_roles_once():
	row = RoleChoice("outage_alerts", ("Acme IT", "System Manager"))
	with (
		mock.patch.object(choices, "hook_functions", return_value=[lambda: [row]]),
		mock.patch.object(outages, "frappe") as frappe,
		mock.patch.object(outages, "get_users_with_role", side_effect=USERS.get),
	):
		frappe.cache = FrappeCache()
		outages.went_down("Radar", ServiceError("down", FailureKind.TIMEOUT), "Google")

	assert frappe.enqueue.call_args.kwargs["users"] == ["it@example.com", "ann@example.com"]
