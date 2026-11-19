# License: MIT

import pytest

from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.external_apps.validate_apps import validate_apps


def _app(app_id="acme-ai", title="Acme AI", url="{hub_url}/chat/") -> ExternalApp:
	return ExternalApp(app_id=app_id, title=title, url=url, roles=("AI-Staff",))


def test_a_good_list_passes():
	validate_apps([_app(), _app("desk", "Desk", "{hub_url}/{desk_url}")])


@pytest.mark.parametrize("app_id", ["Acme AI", "acme_ai", "-x", ""])
def test_an_app_id_that_is_not_lower_case_letters_digits_and_hyphens_is_refused(app_id):
	with pytest.raises(AppListError, match="App id"):
		validate_apps([_app(app_id)])


def test_the_same_app_id_twice_is_refused():
	with pytest.raises(AppListError, match="twice"):
		validate_apps([_app(), _app()])


def test_an_app_with_no_title_or_no_url_is_refused():
	with pytest.raises(AppListError, match="no title"):
		validate_apps([_app(title=" ")])
	with pytest.raises(AppListError, match="no URL"):
		validate_apps([_app(url="")])


def test_a_placeholder_the_site_config_does_not_fill_is_refused():
	with pytest.raises(AppListError, match=r"\{hub_ur\}"):
		validate_apps([_app(url="{hub_ur}/chat/")])
