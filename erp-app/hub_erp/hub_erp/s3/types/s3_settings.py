# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class S3Settings:
	"""The bucket that holds attachments and daily backups."""

	endpoint_url: str
	region_name: str
	bucket_name: str
	access_key_id: str
	secret_access_key: str
