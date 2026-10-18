# License: MIT

import sys
from collections.abc import Mapping

from hub_erp.s3.types.s3_settings import S3Settings
from hub_erp.shared.environment import PROD, deployment, read_setting


def load_s3_settings(environ: Mapping[str, str]) -> S3Settings | None:
	"""The bucket from the ERPNEXT_S3_* keys, or None when ERPNEXT_S3_BUCKET is empty.

	Without a bucket, files stay on the sites volume. Dev does that on purpose. Prod gets a warning.
	With a bucket, the other four keys are required.
	"""
	if not environ.get("S3_BUCKET", "").strip():
		if deployment(environ) == PROD:
			print(
				"ERPNEXT_S3_BUCKET is empty in secrets/prod.env: files stay on the server "
				"and backups are not copied off it.",
				file=sys.stderr,
			)
		return None
	return S3Settings(
		endpoint_url=read_setting(environ, "S3_ENDPOINT_URL"),
		region_name=read_setting(environ, "S3_REGION"),
		bucket_name=read_setting(environ, "S3_BUCKET"),
		access_key_id=read_setting(environ, "S3_ACCESS_KEY_ID"),
		secret_access_key=read_setting(environ, "S3_SECRET_ACCESS_KEY"),
	)
