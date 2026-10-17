# License: MIT

import pytest

from hub_erp.shared.environment import deployment, read_setting
from hub_erp.shared.types.setup_error import SetupError


def test_the_deployment_is_the_one_hub_erp_env_names():
	assert deployment({"HUB_ERP_ENV": "prod"}) == "prod"
	assert deployment({"HUB_ERP_ENV": "dev"}) == "dev"


@pytest.mark.parametrize("environ", [{}, {"HUB_ERP_ENV": ""}, {"HUB_ERP_ENV": "staging"}])
def test_any_other_deployment_is_refused(environ):
	with pytest.raises(SetupError, match="HUB_ERP_ENV must be dev or prod"):
		deployment(environ)


def test_a_setting_that_is_set_is_returned_trimmed():
	assert (
		read_setting({"HUB_ERP_ENV": "prod", "HUB_ORIGIN": " https://hub.example.com "}, "HUB_ORIGIN")
		== "https://hub.example.com"
	)


def test_dev_falls_back_to_its_default():
	environ = {"HUB_ERP_ENV": "dev", "HUB_ORIGIN": ""}
	assert read_setting(environ, "HUB_ORIGIN", "http://hub.localhost") == "http://hub.localhost"


def test_a_set_value_beats_the_dev_default():
	environ = {"HUB_ERP_ENV": "dev", "HUB_ORIGIN": "https://mine.example.com"}
	assert read_setting(environ, "HUB_ORIGIN", "http://hub.localhost") == "https://mine.example.com"


def test_prod_with_an_empty_setting_names_the_key_and_the_file():
	with pytest.raises(SetupError) as error:
		read_setting({"HUB_ERP_ENV": "prod"}, "HUB_ORIGIN", "http://hub.localhost")
	assert str(error.value) == "ERPNEXT_HUB_ORIGIN must be set in secrets/prod.env."


def test_dev_with_no_default_names_the_key_and_the_file():
	with pytest.raises(SetupError) as error:
		read_setting({"HUB_ERP_ENV": "dev"}, "HUB_SECRET")
	assert str(error.value) == "ERPNEXT_HUB_SECRET must be set in secrets/dev.env."
