# License: MIT

from unittest import mock

from hub_erp.job_events.bucket import apply_retention

BUCKET = "acme-erp"
OURS = {
	"ID": "hub-core-job-events",
	"Filter": {"Prefix": "job-events/"},
	"Status": "Enabled",
	"Expiration": {"Days": 400},
	"NoncurrentVersionExpiration": {"NoncurrentDays": 1},
}
BACKUPS = {
	"ID": "old-backups",
	"Filter": {"Prefix": "backups/"},
	"Status": "Enabled",
	"Expiration": {"Days": 30},
}


class S3Error(Exception):
	def __init__(self, code):
		self.response = {"Error": {"Code": code}}


def _client(rules=None, read_error=None, write_error=None):
	client = mock.Mock()
	if read_error:
		client.get_bucket_lifecycle_configuration.side_effect = S3Error(read_error)
	else:
		client.get_bucket_lifecycle_configuration.return_value = {"Rules": rules or []}
	if write_error:
		client.put_bucket_lifecycle_configuration.side_effect = S3Error(write_error)
	return client


def test_the_rule_deletes_job_events_after_400_days_and_keeps_the_buckets_other_rules():
	client = _client(rules=[BACKUPS])

	assert apply_retention(client, BUCKET) == "set"

	client.put_bucket_lifecycle_configuration.assert_called_once_with(
		Bucket=BUCKET, LifecycleConfiguration={"Rules": [BACKUPS, OURS]}
	)


def test_a_bucket_with_no_rules_yet_gets_the_rule():
	client = _client(read_error="NoSuchLifecycleConfiguration")

	assert apply_retention(client, BUCKET) == "set"

	client.put_bucket_lifecycle_configuration.assert_called_once_with(
		Bucket=BUCKET, LifecycleConfiguration={"Rules": [OURS]}
	)


def test_a_rule_already_there_is_not_written_again():
	client = _client(rules=[BACKUPS, OURS])

	assert apply_retention(client, BUCKET) == "already set"

	client.put_bucket_lifecycle_configuration.assert_not_called()


def test_an_older_form_of_the_rule_is_replaced():
	client = _client(rules=[{**OURS, "Expiration": {"Days": 30}}, BACKUPS])

	apply_retention(client, BUCKET)

	client.put_bucket_lifecycle_configuration.assert_called_once_with(
		Bucket=BUCKET, LifecycleConfiguration={"Rules": [BACKUPS, OURS]}
	)


def test_a_bucket_that_takes_no_lifecycle_rule_is_left_and_setup_says_to_set_it_by_hand():
	client = _client(write_error="NotImplemented")

	assert "set the rule by hand" in apply_retention(client, BUCKET)


def test_a_bucket_whose_rules_cannot_be_read_is_not_written():
	client = _client(read_error="AccessDenied")

	assert "set the rule by hand" in apply_retention(client, BUCKET)

	client.put_bucket_lifecycle_configuration.assert_not_called()
