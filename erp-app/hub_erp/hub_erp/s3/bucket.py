# License: MIT
"""Points the Solufy S3 app (`erpnext_s3_integration`) at the bucket. Attachments and daily backups go there.

The company installs that app on the site. Without it, setup skips this step.
"""

import frappe

from hub_erp.s3.types.s3_settings import S3Settings

S3_APP = "erpnext_s3_integration"


def s3_app_installed() -> bool:
	"""True when the S3 app is installed on this site."""
	return S3_APP in frappe.get_installed_apps()


def apply_s3_settings(settings: S3Settings) -> bool:
	"""True when it saved S3 Integration Settings; False when they already said this."""
	doc = frappe.get_single("S3 Integration Settings")
	wanted = {
		"endpoint_url": settings.endpoint_url,
		"region_name": settings.region_name,
		"bucket_name": settings.bucket_name,
		"aws_access_key_id": settings.access_key_id,
		"aws_secret_access_key": settings.secret_access_key,
		"use_path_style": 1,
		"enable_attachments_s3": 1,
		"enable_backups_s3": 1,
		"upload_db_backup": 1,
		"upload_files_backup": 1,
		"delete_from_s3_on_file_delete": 1,
		"delete_backups_older_than_days": settings.backup_retention_days,
		"backup_cron_expression": settings.backup_cron,
	}
	if all(_current(doc, field) == value for field, value in wanted.items()):
		return False
	doc.update(wanted)
	doc.save()
	return True


def _current(doc, field: str):
	# A Password field reads back as asterisks; get_password decrypts it.
	if field == "aws_secret_access_key":
		return doc.get_password(field, raise_exception=False)
	return doc.get(field)
