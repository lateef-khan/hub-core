# License: MIT

from types import SimpleNamespace

import pytest

from hub_erp.external_apps.settings_record import app_from_row
from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.external_apps.validate_apps import validate_apps


def _row(app_id="acme-ai", title="Acme AI", logo=None, url="{hub_url}/chat/", roles=None):
	return SimpleNamespace(app_id=app_id, title=title, logo=logo, url=url, roles=roles)


def test_a_row_becomes_an_app_with_one_role_per_line():
	row = _row(logo="/files/acme.svg", roles="AI-Staff\n\n AI-Admin \n")
	assert app_from_row(row) == ExternalApp(
		app_id="acme-ai",
		title="Acme AI",
		logo="/files/acme.svg",
		url="{hub_url}/chat/",
		roles=("AI-Staff", "AI-Admin"),
	)


def test_a_row_with_empty_fields_becomes_an_app_of_empty_strings():
	assert app_from_row(_row(None, None, None, None, None)) == ExternalApp(
		app_id="", title="", logo="", url="", roles=()
	)


@pytest.mark.parametrize(
	("row", "message"),
	[
		(_row(app_id=None), "App id"),
		(_row(title=None), "no title"),
		(_row(url=None), "no URL"),
	],
)
def test_a_row_with_an_empty_field_is_refused_with_its_own_message(row, message):
	with pytest.raises(AppListError, match=message):
		validate_apps([app_from_row(row)])
