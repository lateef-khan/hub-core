# License: MIT

from unittest import mock

import pytest

from hub_erp.external_apps import apply_external_apps as module
from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp

EXTERNAL_APPS = (
	ExternalApp(
		app_id="desk",
		title="Desk",
		logo="/d.svg",
		url="{hub_url}/signin?returnUrl=/v1/hub/desk/open",
		roles=("Support Team",),
	),
	ExternalApp(
		app_id="acme-ai",
		title="Acme AI",
		logo="/a.svg",
		url="{hub_url}/signin?returnUrl=/chat/",
		roles=("AI-Staff",),
	),
)


@pytest.fixture
def record():
	with (
		mock.patch.object(module, "read_apps") as read_apps,
		mock.patch.object(module, "write_apps") as write_apps,
	):
		yield read_apps, write_apps


def test_a_record_with_a_different_list_is_written_with_the_wanted_one(record):
	read_apps, write_apps = record
	read_apps.return_value = []
	assert module.apply_external_apps(EXTERNAL_APPS) is True
	write_apps.assert_called_once_with(list(EXTERNAL_APPS))


def test_a_record_that_already_holds_the_list_is_not_saved_again(record):
	read_apps, write_apps = record
	read_apps.return_value = list(EXTERNAL_APPS)
	assert module.apply_external_apps(EXTERNAL_APPS) is False
	write_apps.assert_not_called()


def test_an_app_added_by_hand_does_not_last(record):
	read_apps, write_apps = record
	by_hand = ExternalApp(app_id="extra", title="Extra", url="https://example.com", roles=("System Manager",))
	read_apps.return_value = [*EXTERNAL_APPS, by_hand]
	assert module.apply_external_apps(EXTERNAL_APPS) is True
	write_apps.assert_called_once_with(list(EXTERNAL_APPS))


def test_a_list_the_drawer_cannot_use_is_refused_before_the_record_is_touched(record):
	read_apps, write_apps = record
	bad = ExternalApp(app_id="Bad Id", title="Bad", url="https://example.com", roles=())
	with pytest.raises(AppListError):
		module.apply_external_apps([bad])
	read_apps.assert_not_called()
	write_apps.assert_not_called()
