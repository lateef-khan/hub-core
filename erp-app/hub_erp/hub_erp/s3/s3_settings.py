# License: MIT

import sys
from collections.abc import Mapping

from hub_erp.s3.types.s3_settings import BACKUP_CRON, BACKUP_RETENTION_DAYS, S3Settings
from hub_erp.shared.environment import PROD, deployment, read_setting
from hub_erp.shared.types.setup_error import SetupError


def load_s3_settings(environ: Mapping[str, str]) -> S3Settings | None:
	"""The bucket from the ERPNEXT_S3_* keys, or None when ERPNEXT_S3_BUCKET is empty.

	Without a bucket, files stay on the sites volume. Dev does that on purpose. Prod gets a warning.
	With a bucket, the other four keys are required. S3_BACKUP_RETENTION_DAYS and S3_BACKUP_CRON may stay empty:
	the bucket then keeps a backup 30 days, and the backup runs every day at 02:00 site time.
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
		backup_retention_days=_retention_days(environ),
		backup_cron=_backup_cron(environ),
	)


def _retention_days(environ: Mapping[str, str]) -> int:
	value = environ.get("S3_BACKUP_RETENTION_DAYS", "").strip()
	if not value:
		return BACKUP_RETENTION_DAYS
	if not value.isdigit() or int(value) == 0:
		# 0 is the S3 app's "never delete": the bucket would grow with no end.
		raise SetupError("ERPNEXT_S3_BACKUP_RETENTION_DAYS must be a whole number of days, 1 or more.")
	return int(value)


def _backup_cron(environ: Mapping[str, str]) -> str:
	value = environ.get("S3_BACKUP_CRON", "").strip()
	if not value:
		return BACKUP_CRON
	from croniter import croniter

	if not croniter.is_valid(value):
		raise SetupError("ERPNEXT_S3_BACKUP_CRON must be a cron line, such as 0 2 * * *.")
	return value
