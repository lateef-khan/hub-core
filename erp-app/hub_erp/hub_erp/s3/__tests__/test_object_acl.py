# License: MIT

import importlib
import io
import sys
import types
from unittest import mock
from urllib.parse import parse_qs, urlparse

import botocore.session
import pytest
from botocore.awsrequest import AWSResponse
from urllib3 import HTTPResponse

from hub_erp.s3 import object_acl

MULTIPART_REPLY = (
	b"<InitiateMultipartUploadResult><Bucket>b</Bucket><Key>k</Key>"
	b"<UploadId>u</UploadId></InitiateMultipartUploadResult>"
)


def s3_client():
	"""A real botocore S3 client whose requests are kept, not sent. Returns (client, sent requests)."""
	client = botocore.session.get_session().create_client(
		"s3",
		region_name="us-east-005",
		endpoint_url="https://s3.us-east-005.backblazeb2.com",
		aws_access_key_id="id",
		aws_secret_access_key="secret",
	)
	sent = []

	def keep(request, **_kwargs):
		sent.append(request)
		body = MULTIPART_REPLY if "uploads" in parse_qs(urlparse(request.url).query) else b""
		raw = HTTPResponse(body=io.BytesIO(body), preload_content=False)
		return AWSResponse(request.url, 200, {}, raw)

	client.meta.events.register("before-send.s3", keep)
	return client, sent


def header(request, name: str) -> str:
	value = request.headers[name]
	return value.decode() if isinstance(value, bytes) else value


def test_without_the_handler_botocore_sends_the_acl_header_that_b2_rejects():
	client, sent = s3_client()
	client.put_object(Bucket="b", Key="k", Body=b"x", ACL="public-read")
	assert header(sent[0], "x-amz-acl") == "public-read"


def test_a_put_object_with_an_acl_goes_out_without_the_header_and_keeps_its_other_headers():
	client, sent = s3_client()
	object_acl.strip_acl_from(client)
	client.put_object(Bucket="b", Key="k", Body=b"x", ACL="public-read", ContentType="image/png")
	assert "x-amz-acl" not in sent[0].headers
	assert header(sent[0], "Content-Type") == "image/png"


def test_a_create_multipart_upload_with_an_acl_goes_out_without_the_header():
	client, sent = s3_client()
	object_acl.strip_acl_from(client)
	client.create_multipart_upload(Bucket="b", Key="k", ACL="public-read", ContentType="image/png")
	assert "x-amz-acl" not in sent[0].headers
	assert header(sent[0], "Content-Type") == "image/png"


def fake_s3_app():
	"""The S3 app's module, with an `S3Client` that builds a botocore client the way the app does."""
	s3_client_module = types.ModuleType("erpnext_s3_integration.s3_client")

	class S3Client:
		def setup_client(self):
			self._client, self.sent = s3_client()

		def set_object_acl(self, key, is_public):
			self._client.put_object_acl(Bucket="b", Key=key, ACL="public-read" if is_public else "private")

	s3_client_module.S3Client = S3Client
	package = types.ModuleType("erpnext_s3_integration")
	package.s3_client = s3_client_module
	return {"erpnext_s3_integration": package, "erpnext_s3_integration.s3_client": s3_client_module}, S3Client


def test_install_makes_every_client_the_s3_app_builds_strip_the_acl():
	modules, s3_client_class = fake_s3_app()
	with mock.patch.dict(sys.modules, modules):
		object_acl.install()
		app_client = s3_client_class()
		app_client.setup_client()
		app_client._client.put_object(Bucket="b", Key="k", Body=b"x", ACL="public-read")
	assert "x-amz-acl" not in app_client.sent[0].headers


def test_after_install_making_a_file_public_or_private_sends_nothing():
	modules, s3_client_class = fake_s3_app()
	with mock.patch.dict(sys.modules, modules):
		object_acl.install()
		app_client = s3_client_class()
		app_client.setup_client()
		app_client.set_object_acl("k", is_public=True)
		app_client.set_object_acl("k", is_public=False)
	assert app_client.sent == []


def test_installing_twice_wraps_setup_client_once():
	modules, s3_client_class = fake_s3_app()
	with mock.patch.dict(sys.modules, modules):
		object_acl.install()
		first = s3_client_class.setup_client
		object_acl.install()
	assert s3_client_class.setup_client is first


def test_install_does_nothing_when_the_s3_app_is_not_on_the_bench():
	with mock.patch.dict(sys.modules, {"erpnext_s3_integration": None}):
		object_acl.install()


def hook_functions(name: str):
	"""Resolves the dotted paths hooks.py lists under `name`, as the framework does when it runs the hook."""
	from hub_erp import hooks

	functions = []
	for path in getattr(hooks, name):
		module, _, attribute = path.rpartition(".")
		functions.append(getattr(importlib.import_module(module), attribute))
	return functions


@pytest.mark.parametrize("hook", ["before_request", "before_job"])
def test_every_request_and_job_hook_makes_the_s3_app_client_strip_the_acl(hook):
	modules, s3_client_class = fake_s3_app()
	with mock.patch.dict(sys.modules, modules):
		for function in hook_functions(hook):
			function()
		app_client = s3_client_class()
		app_client.setup_client()
		app_client._client.put_object(Bucket="b", Key="k", Body=b"x", ACL="public-read")
	assert "x-amz-acl" not in app_client.sent[0].headers
