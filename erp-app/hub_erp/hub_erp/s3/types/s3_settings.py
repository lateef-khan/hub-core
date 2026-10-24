# License: MIT

from dataclasses import dataclass

# The S3 app's own defaults, pinned here so a change in the UI or in an update of the app does not move them.
BACKUP_RETENTION_DAYS = 30
# Every day at 02:00 site time (System Settings' time zone).
BACKUP_CRON = "0 2 * * *"


@dataclass(frozen=True)
class S3Settings:
	"""The bucket that holds attachments and daily backups, and how long a backup stays there."""

	endpoint_url: str
	region_name: str
	bucket_name: str
	access_key_id: str
	secret_access_key: str
	backup_retention_days: int = BACKUP_RETENTION_DAYS
	backup_cron: str = BACKUP_CRON
