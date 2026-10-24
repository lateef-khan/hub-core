# License: MIT

from unittest import mock

from hub_erp.s3 import bucket
from hub_erp.s3.types.s3_settings import S3Settings

SETTINGS = S3Settings("https://s3.example.com", "auto", "acme-erp", "key", "secret")
SAVED = {
	"endpoint_url": "https://s3.example.com",
	"region_name": "auto",
	"bucket_name": "acme-erp",
	"aws_access_key_id": "key",
	"use_path_style": 1,
	"enable_attachments_s3": 1,
	"enable_backups_s3": 1,
	"upload_db_backup": 1,
	"upload_files_backup": 1,
	"delete_from_s3_on_file_delete": 1,
	"delete_backups_older_than_days": 30,
	"backup_cron_expression": "0 2 * * *",
}


def _doc(secret, **overrides):
	doc = mock.MagicMock()
	values = {**SAVED, **overrides}
	doc.get.side_effect = values.get
	doc.get_password.return_value = secret
	return doc


def test_empty_settings_are_saved_with_the_bucket_and_the_switches_on():
	doc = _doc(None, bucket_name="")
	with mock.patch.object(bucket, "frappe") as frappe:
		frappe.get_single.return_value = doc
		assert bucket.apply_s3_settings(SETTINGS) is True
	doc.update.assert_called_once_with({**SAVED, "aws_secret_access_key": "secret"})
	doc.save.assert_called_once_with()


def test_settings_that_already_say_this_are_not_saved():
	doc = _doc("secret")
	with mock.patch.object(bucket, "frappe") as frappe:
		frappe.get_single.return_value = doc
		assert bucket.apply_s3_settings(SETTINGS) is False
	doc.save.assert_not_called()


def test_a_changed_secret_alone_is_saved():
	doc = _doc("old secret")
	with mock.patch.object(bucket, "frappe") as frappe:
		frappe.get_single.return_value = doc
		assert bucket.apply_s3_settings(SETTINGS) is True
	doc.save.assert_called_once_with()


def test_a_backup_rule_changed_in_the_ui_is_set_back_to_30_days_at_two_in_the_morning():
	doc = _doc("secret", delete_backups_older_than_days=0, backup_cron_expression="0 */6 * * *")
	with mock.patch.object(bucket, "frappe") as frappe:
		frappe.get_single.return_value = doc
		assert bucket.apply_s3_settings(SETTINGS) is True
	saved = doc.update.call_args.args[0]
	assert saved["delete_backups_older_than_days"] == 30
	assert saved["backup_cron_expression"] == "0 2 * * *"


def test_the_step_runs_only_on_a_site_with_the_s3_app():
	with mock.patch.object(bucket, "frappe") as frappe:
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "erpnext_s3_integration", "hub_erp"]
		assert bucket.s3_app_installed() is True
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
		assert bucket.s3_app_installed() is False
