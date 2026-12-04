# License: MIT
"""Stops the S3 app from sending an object ACL, with an upload or on its own.

`erpnext_s3_integration` adds `x-amz-acl: public-read` to every public File. Backblaze B2 takes an ACL
on PutObject only when it equals the bucket's own, and the bucket is private. For any other value it
answers with a reply that has no status line, which botocore reports as "Connection was closed before
we received a valid response". Public and private files then both go up with no ACL, and the bucket's
own setting decides who can read them.

When a File on S3 turns public or private, the S3 app also sets the object's ACL with PutObjectAcl
(`S3Client.set_object_acl`). On the private bucket that changes nothing a user sees: the S3 app's `/s3/`
route checks the framework's File read rule and serves the file through its own short-lived link. So
`set_object_acl` does nothing here.

The S3 app's source is not ours to edit, so `install()` wraps `S3Client.setup_client` and puts a
handler on the boto3 client it builds, and puts `keep_bucket_acl` in place of `S3Client.set_object_acl`.
hooks.py runs `install()` before every web request and every background job, and the site setup
(site_setup/run.py) runs it before its first step.
"""

import functools

ACL_EVENTS = (
	"before-parameter-build.s3.PutObject",
	"before-parameter-build.s3.CreateMultipartUpload",
)
_MARK = "_hub_erp_strips_acl"


def drop_acl(params: dict, **_kwargs) -> None:
	"""A botocore `before-parameter-build` handler: takes `ACL` out of the call's parameters."""
	params.pop("ACL", None)


def strip_acl_from(client) -> None:
	"""Puts `drop_acl` on a boto3 S3 client's PutObject and CreateMultipartUpload (the calls an upload makes)."""
	for event in ACL_EVENTS:
		client.meta.events.register(event, drop_acl)


def keep_bucket_acl(client, key: str, is_public: bool) -> None:
	"""Stands in for `S3Client.set_object_acl`: sends nothing, so the object keeps the bucket's own setting."""


def install() -> None:
	"""Makes every `S3Client` the S3 app builds strip the ACL, and send no ACL of its own. Safe to call
	again. Does nothing when the S3 app is not on this bench.

	It does not import boto3: the S3 app loads that late on purpose, and it costs about half a second.
	"""
	try:
		from erpnext_s3_integration.s3_client import S3Client
	except ModuleNotFoundError:
		return
	original = S3Client.setup_client
	if getattr(original, _MARK, False):
		return

	@functools.wraps(original)
	def setup_client(self):
		original(self)
		strip_acl_from(self._client)

	setattr(setup_client, _MARK, True)
	S3Client.setup_client = setup_client
	S3Client.set_object_acl = keep_bucket_acl
