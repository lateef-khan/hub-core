# License: MIT

from unittest import mock

import pytest

from hub_erp.integration_request import retry as module


class Request(dict):
	"""An Integration Request as the framework gives it: a dict whose keys read as attributes too."""

	__getattr__ = dict.get

	def set_onload(self, key, value):
		self.setdefault("onload", {})[key] = value

	def check_permission(self, _permission):
		pass


class Thrown(Exception):
	"""What `frappe.throw` raises here."""


def raise_thrown(message, *_args, **_kwargs):
	raise Thrown(message)


@pytest.fixture
def site():
	"""Two Integration Requests: a failed partner send, whose service names a retry, and a failed payment of the framework's
	own, whose service has none."""
	retried = []
	requests = {
		"IR-1": Request(name="IR-1", integration_request_service="Partner send", status="Failed"),
		"IR-2": Request(name="IR-2", integration_request_service="Razorpay", status="Failed"),
	}
	retries = {"Partner send": "acme.partner.retry"}
	functions = {"acme.partner.retry": lambda request: retried.append(request.name) or "MAT-DN-00001"}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "hook_settings", side_effect=lambda _key: retries),
	):
		frappe.get_doc.side_effect = lambda _doctype, name: requests[name]
		frappe.get_attr.side_effect = functions.__getitem__
		frappe.throw.side_effect = raise_thrown
		yield requests, retried


def test_retry_runs_the_retry_of_the_service_that_made_the_request(site):
	_, retried = site
	assert module.retry("IR-1") == "MAT-DN-00001"
	assert retried == ["IR-1"]


def test_a_service_with_no_retry_cannot_be_retried(site):
	with pytest.raises(Thrown, match="has no retry"):
		module.retry("IR-2")


def test_only_a_failed_request_is_retried(site):
	requests, retried = site
	requests["IR-1"]["status"] = "Completed"
	with pytest.raises(Thrown, match="Only a failed"):
		module.retry("IR-1")
	assert retried == []


def test_the_form_shows_retry_on_a_failed_request_whose_service_has_one(site):
	requests, _retried = site
	requests["IR-3"] = Request(name="IR-3", integration_request_service="Partner send", status="Queued")
	for request in requests.values():
		module.show_retry(request)

	assert {name: request["onload"]["retry"] for name, request in requests.items()} == {
		"IR-1": True,
		"IR-2": False,
		"IR-3": False,
	}
