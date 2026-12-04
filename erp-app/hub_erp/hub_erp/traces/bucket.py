# License: MIT
"""The day files of job spans in the site's bucket, and the bucket's rule that deletes them (docs/erp-app/traces.md).

The bucket is the one the S3 app (`erpnext_s3_integration`) has in S3 Integration Settings (s3/bucket.py). The calls go
through the boto3 client of the S3 app's own `S3Client`.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

import frappe

from hub_erp.s3.bucket import s3_app_installed

PREFIX = "traces/"
# The column set of the files. A new one gets a new folder, so a reader knows what it reads. v2 renamed `job` to
# `operation`.
LAYOUT = "v2"
CONTENT_TYPE = "application/vnd.apache.parquet"
# How long the bucket keeps a day file.
RETENTION_DAYS = 400
# How long a link to a day file works (the page's reader, `api.get_day_links`).
LINK_SECONDS = 300
RULE_ID = "hub-core-traces"
# What a bucket answers for an object, or a rule set, that is not there.
NOT_FOUND = frozenset({"NoSuchKey", "NotFound", "404", "NoSuchLifecycleConfiguration"})


class UploadMismatch(Exception):
	"""The bucket holds a different size than was sent."""


def day_key(site: str, day: date) -> str:
	"""`traces/v2/<site>/<YYYY>/<YYYY-MM-DD>.parquet`: one file per site and day."""
	return f"{PREFIX}{LAYOUT}/{site}/{day:%Y}/{day.isoformat()}.parquet"


@dataclass(frozen=True)
class DayFile:
	"""A day file in the bucket, as a page caches it: its day and a version tag, the ETag and size the bucket lists.
	The tag changes when the file is shipped again with more spans."""

	day: date
	etag: str
	size: int


class DayFiles:
	"""The day files of one site in a bucket."""

	def __init__(self, client, bucket: str, site: str):
		self._client = client
		self._bucket = bucket
		self._site = site

	def get(self, day: date) -> bytes | None:
		"""The day's file, or None when the bucket has none."""
		try:
			reply = self._client.get_object(Bucket=self._bucket, Key=day_key(self._site, day))
		except Exception as error:
			if _code(error) in NOT_FOUND:
				return None
			raise

		return reply["Body"].read()

	def days(self, first: date, last: date) -> list[DayFile]:
		"""The days from `first` to `last`, both included, that have a file in the bucket, oldest first, each with
		the version tag of its file (the listing's ETag and size)."""
		found = []

		for year in range(first.year, last.year + 1):
			for entry in self._entries(f"{PREFIX}{LAYOUT}/{self._site}/{year}/"):
				key = entry["Key"]
				try:
					day = date.fromisoformat(key.rsplit("/", 1)[-1].removesuffix(".parquet"))
				except ValueError:
					continue
				if first <= day <= last and key == day_key(self._site, day):
					found.append(
						DayFile(day, str(entry.get("ETag", "")).strip('"'), int(entry.get("Size", 0)))
					)

		return sorted(found, key=lambda file: file.day)

	def link(self, day: date) -> str:
		"""A link that reads the day's file with a plain GET, for `LINK_SECONDS`."""
		return self._client.generate_presigned_url(
			"get_object",
			Params={"Bucket": self._bucket, "Key": day_key(self._site, day)},
			ExpiresIn=LINK_SECONDS,
		)

	def _entries(self, prefix: str) -> Iterator[dict]:
		token = None

		while True:
			arguments = {"Bucket": self._bucket, "Prefix": prefix}
			if token:
				arguments["ContinuationToken"] = token
			reply = self._client.list_objects_v2(**arguments)

			yield from reply.get("Contents", [])

			token = reply.get("NextContinuationToken")
			if not reply.get("IsTruncated") or not token:
				return

	def put(self, day: date, data: bytes) -> None:
		"""Writes the day's file over the one there, then checks the bucket holds all of it."""
		key = day_key(self._site, day)
		self._client.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=CONTENT_TYPE)

		stored = self._client.head_object(Bucket=self._bucket, Key=key)["ContentLength"]
		if stored != len(data):
			raise UploadMismatch(f"{key}: sent {len(data)} bytes, the bucket holds {stored}")


def site_day_files() -> DayFiles | None:
	"""The site's day files, or None when the site has no bucket: no S3 app, or no bucket name in its settings."""
	if not s3_app_installed():
		return None

	if not frappe.db.get_single_value("S3 Integration Settings", "bucket_name"):
		return None

	from erpnext_s3_integration.s3_client import S3Client

	s3 = S3Client()
	return DayFiles(s3.client, s3.bucket_name, frappe.local.site)


def apply_traces_retention() -> str:
	"""Site setup's step, after the bucket is in S3 Integration Settings: `apply_retention` on that bucket."""
	from erpnext_s3_integration.s3_client import S3Client

	s3 = S3Client()
	return apply_retention(s3.client, s3.bucket_name)


def apply_retention(client, bucket: str) -> str:
	"""Adds the rule that deletes a day file `RETENTION_DAYS` after its upload to the bucket's lifecycle, and keeps
	the bucket's other rules. Returns what it did, for the setup log. A bucket whose S3 API has no lifecycle rules
	(Backblaze B2 without versioning, say) is left as it is: the rule is then set by hand (the doc says how)."""
	try:
		rules = client.get_bucket_lifecycle_configuration(Bucket=bucket).get("Rules", [])
	except Exception as error:  # noqa: BLE001 - any refusal is told in the setup log; setup goes on
		if _code(error) not in NOT_FOUND:
			return f"the bucket's lifecycle rules could not be read ({_code(error) or type(error).__name__}); set the rule by hand"
		rules = []

	ours = _rule()
	if ours in rules:
		return "already set"

	others = [rule for rule in rules if rule.get("ID") != RULE_ID]
	try:
		client.put_bucket_lifecycle_configuration(
			Bucket=bucket, LifecycleConfiguration={"Rules": [*others, ours]}
		)
	except Exception as error:  # noqa: BLE001 - any refusal is told in the setup log; setup goes on
		return f"the bucket took no lifecycle rule ({_code(error) or type(error).__name__}); set the rule by hand"

	return "set"


def _rule() -> dict:
	# On a versioned bucket, an expired file becomes an old version: the second part deletes that a day later.
	return {
		"ID": RULE_ID,
		"Filter": {"Prefix": PREFIX},
		"Status": "Enabled",
		"Expiration": {"Days": RETENTION_DAYS},
		"NoncurrentVersionExpiration": {"NoncurrentDays": 1},
	}


def failure(error: Exception) -> str:
	"""What to log of a failed call: the S3 error code, else the error's class. Never its message, which can hold the
	bucket's address or an object's key."""
	return _code(error) or type(error).__name__


def _code(error: Exception) -> str:
	"""The S3 error code of a botocore `ClientError`, or '' for any other error."""
	response = getattr(error, "response", None) or {}
	return str(response.get("Error", {}).get("Code", ""))
