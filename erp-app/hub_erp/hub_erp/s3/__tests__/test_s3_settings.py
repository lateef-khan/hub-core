# License: MIT

import pytest

from hub_erp.s3.s3_settings import load_s3_settings
from hub_erp.s3.types.s3_settings import S3Settings
from hub_erp.shared.types.setup_error import SetupError

BUCKET = {
	"S3_ENDPOINT_URL": "https://acct.r2.cloudflarestorage.com",
	"S3_REGION": "auto",
	"S3_BUCKET": "acme-erp",
	"S3_ACCESS_KEY_ID": "key",
	"S3_SECRET_ACCESS_KEY": "secret",
}


def test_a_bucket_gives_the_five_keys():
	assert load_s3_settings({"HUB_ERP_ENV": "prod", **BUCKET}) == S3Settings(
		endpoint_url="https://acct.r2.cloudflarestorage.com",
		region_name="auto",
		bucket_name="acme-erp",
		access_key_id="key",
		secret_access_key="secret",
		backup_retention_days=30,
		backup_cron="0 2 * * *",
	)


def test_the_company_may_keep_backups_longer_and_run_them_at_another_hour():
	settings = load_s3_settings(
		{"HUB_ERP_ENV": "prod", **BUCKET, "S3_BACKUP_RETENTION_DAYS": "90", "S3_BACKUP_CRON": "30 3 * * *"}
	)
	assert (settings.backup_retention_days, settings.backup_cron) == (90, "30 3 * * *")


@pytest.mark.parametrize("days", ["0", "-5", "thirty"])
def test_a_retention_that_would_never_delete_or_is_not_a_number_stops_setup(days):
	with pytest.raises(SetupError, match="ERPNEXT_S3_BACKUP_RETENTION_DAYS must be a whole number of days"):
		load_s3_settings({"HUB_ERP_ENV": "prod", **BUCKET, "S3_BACKUP_RETENTION_DAYS": days})


@pytest.mark.parametrize("cron", ["every night", "0 25 * * *", "0 2 * *"])
def test_a_backup_cron_that_is_not_a_cron_line_stops_setup(cron):
	with pytest.raises(SetupError, match="ERPNEXT_S3_BACKUP_CRON must be a cron line"):
		load_s3_settings({"HUB_ERP_ENV": "prod", **BUCKET, "S3_BACKUP_CRON": cron})


def test_dev_without_a_bucket_keeps_files_on_the_volume_and_says_nothing(capsys):
	assert load_s3_settings({"HUB_ERP_ENV": "dev"}) is None
	assert capsys.readouterr().err == ""


def test_prod_without_a_bucket_warns_that_files_stay_on_the_server(capsys):
	assert load_s3_settings({"HUB_ERP_ENV": "prod", "S3_BUCKET": ""}) is None
	assert "ERPNEXT_S3_BUCKET is empty in secrets/prod.env" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["S3_ENDPOINT_URL", "S3_REGION", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY"])
def test_a_bucket_without_one_of_its_other_keys_stops_and_names_it(name):
	environ = {"HUB_ERP_ENV": "prod", **{key: value for key, value in BUCKET.items() if key != name}}
	with pytest.raises(SetupError, match=f"ERPNEXT_{name} must be set in secrets/prod.env"):
		load_s3_settings(environ)
