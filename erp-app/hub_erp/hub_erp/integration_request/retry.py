# License: MIT
"""Retry on the framework's Integration Request: a failed request goes again, under the same Request ID, through the retry of
the service that made it.

A service names its retry in the `hub_erp_integration_retry` hook: a dict of Integration Request Service to the dotted
path of a function that takes the Integration Request (`hooks.py` names Hub Core's partner send and cancel). The
function checks what it needs (the partner send checks that the person may change the Sales Order) and returns what
the form shows. The framework's own services (payments) name none, so their requests get no Retry.
"""

import frappe
from frappe import _

from hub_erp.shared.company_hooks import hook_settings

INTEGRATION_REQUEST = "Integration Request"
RETRY_HOOK = "hub_erp_integration_retry"
FAILED = "Failed"


def retry_path(service: str | None) -> str | None:
	return hook_settings(RETRY_HOOK).get(service or "")


def show_retry(doc, method=None) -> None:
	"""Integration Request `onload`: the form shows Retry on a failed request whose service has a retry."""
	doc.set_onload("retry", doc.status == FAILED and bool(retry_path(doc.integration_request_service)))


@frappe.whitelist(methods=["POST"])
def retry(name: str):
	"""The Retry button: runs the retry of the request's service on it."""
	request = frappe.get_doc(INTEGRATION_REQUEST, name)
	request.check_permission("read")
	if request.status != FAILED:
		frappe.throw(_("Only a failed Integration Request is tried again."))

	path = retry_path(request.integration_request_service)
	if not path:
		frappe.throw(_("Service {0} has no retry.").format(request.integration_request_service))

	return frappe.get_attr(path)(request)
