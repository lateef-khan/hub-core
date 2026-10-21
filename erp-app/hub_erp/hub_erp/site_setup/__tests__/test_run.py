# License: MIT

from unittest import mock

import pytest

from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.hub_api.types.api_pair import ApiPair
from hub_erp.shared.types.setup_error import SetupError
from hub_erp.site_setup import run
from hub_erp.site_setup.types.wizard_settings import WizardSettings

DEV = {
	"HUB_ERP_ENV": "dev",
	"BRAND_NAME": "Acme",
	"BRAND_LOGO_FILE": "acme-logo.png",
	"BRAND_LOGO_PATH": "/tmp/brand-logo",
}
BUCKET = {
	"S3_BUCKET": "acme-erp",
	"S3_ENDPOINT_URL": "https://s3.example.com",
	"S3_REGION": "auto",
	"S3_ACCESS_KEY_ID": "key",
	"S3_SECRET_ACCESS_KEY": "secret",
}
COMPANY = WizardSettings("Acme Inc", "AI", "United States", "USD", "America/Chicago", "en")
# hub_erp's own steps, in the order they run.
STEPS = (
	"strip_object_acl",
	"keep_shared_objects",
	"complete_setup_wizard",
	"turn_off_onboarding",
	"apply_purchasing",
	"apply_shop",
	"hide_frappe_help_items",
	"apply_brand",
	"apply_external_apps",
	"ensure_hub_api_user",
	"apply_module_access",
	"apply_s3_settings",
)
# The settings each step reads, read before the first step.
READS = ("load_company_settings", "load_external_apps", "s3_app_installed", "module_map", "hook_functions")


@pytest.fixture
def steps():
	"""Every step is mocked; `calls` records the order they ran in. The company app sets a module map
	and two steps of its own, and the S3 app is installed."""
	calls = mock.Mock()
	with mock.patch.object(run, "frappe") as frappe:
		calls.frappe = frappe
		patches = {
			name: mock.patch.object(run, name)
			for name in (*STEPS, *READS, "site_modules", "unmapped_modules")
		}
		mocks = {name: patch.start() for name, patch in patches.items()}
		for name, step in mocks.items():
			calls.attach_mock(step, name)
			step.return_value = []
		mocks["load_company_settings"].return_value = COMPANY
		mocks["s3_app_installed"].return_value = True
		mocks["module_map"].return_value = {"Stock User": ["Stock"]}
		mocks["complete_setup_wizard"].return_value = True
		mocks["ensure_hub_api_user"].return_value = None
		company_steps = [mock.Mock(return_value="Parts: 3 made."), mock.Mock(return_value=None)]
		for number, step in enumerate(company_steps, 1):
			calls.attach_mock(step, f"company_step_{number}")
		mocks["hook_functions"].return_value = company_steps
		yield calls
		mock.patch.stopall()


def _step_names(calls):
	return [call[0] for call in calls.mock_calls if call[0] in STEPS or call[0].startswith("company_step")]


def test_hub_erps_steps_run_in_order_then_the_company_apps_steps(steps):
	run.setup_site({**DEV, **BUCKET})
	assert _step_names(steps) == [*STEPS, "company_step_1", "company_step_2"]
	steps.hook_functions.assert_called_once_with("hub_erp_setup_steps")
	steps.frappe.db.commit.assert_called_once_with()


def test_a_company_step_gets_the_environment_and_its_line_goes_to_the_log(steps, capsys):
	environ = {**DEV, "PARTS_SOURCE": "x"}
	run.setup_site(environ)
	steps.company_step_1.assert_called_once_with(environ)
	assert "Parts: 3 made.\n" in capsys.readouterr().err


def test_the_wizard_gets_the_company_apps_settings(steps):
	run.setup_site(DEV)
	steps.complete_setup_wizard.assert_called_once_with(COMPANY)


def test_the_company_apps_external_apps_are_written_and_named_in_the_log(steps, capsys):
	desk = ExternalApp("desk", "Desk", "", "{hub_url}/x", ("Support Team",))
	steps.load_external_apps.return_value = [desk]
	steps.apply_external_apps.return_value = True
	run.setup_site(DEV)
	steps.apply_external_apps.assert_called_once_with([desk])
	assert "External apps: Desk; saved.\n" in capsys.readouterr().err


def test_with_no_external_apps_the_record_is_still_made_to_hold_none(steps, capsys):
	run.setup_site(DEV)
	steps.apply_external_apps.assert_called_once_with([])
	assert "External apps: none; already set.\n" in capsys.readouterr().err


def test_without_a_bucket_the_s3_step_is_skipped(steps):
	run.setup_site(DEV)
	assert "apply_s3_settings" not in _step_names(steps)


def test_without_the_s3_app_the_s3_step_is_skipped_and_its_keys_are_not_read(steps, capsys):
	steps.s3_app_installed.return_value = False
	# An S3 key missing would stop setup, if the keys were read.
	run.setup_site({**DEV, "S3_BUCKET": "acme-erp"})
	assert "apply_s3_settings" not in _step_names(steps)
	assert "S3: erpnext_s3_integration is not installed" in capsys.readouterr().err


def test_without_a_module_map_no_user_is_touched(steps, capsys):
	steps.module_map.return_value = {}
	run.setup_site(DEV)
	assert "apply_module_access" not in _step_names(steps)
	assert "no hub_erp_module_access in the company app" in capsys.readouterr().err


def test_a_new_pair_is_returned_for_the_setup_script_to_write(steps):
	steps.ensure_hub_api_user.return_value = ApiPair("key", "secret")
	assert run.setup_site(DEV) == ApiPair("key", "secret")


def test_the_pair_in_secrets_is_handed_to_the_hub_api_step(steps):
	run.setup_site({**DEV, "HUB_API_KEY": "key", "HUB_API_SECRET": "secret"})
	steps.ensure_hub_api_user.assert_called_once_with(ApiPair("key", "secret"))


def test_a_bad_setting_stops_before_any_step_changes_the_site(steps):
	with pytest.raises(SetupError, match="ERPNEXT_S3_REGION"):
		run.setup_site({**DEV, **{key: value for key, value in BUCKET.items() if key != "S3_REGION"}})
	assert _step_names(steps) == []


def test_a_missing_company_setting_stops_before_any_step_changes_the_site(steps):
	steps.load_company_settings.side_effect = SetupError("Set currency in hub_erp_company")
	with pytest.raises(SetupError, match="currency"):
		run.setup_site(DEV)
	assert _step_names(steps) == []


def test_a_bad_external_app_list_stops_before_any_step_changes_the_site(steps):
	steps.load_external_apps.side_effect = AppListError("App 'desk' has no URL.")
	with pytest.raises(SetupError, match="no URL"):
		run.setup_site(DEV)
	assert _step_names(steps) == []


def test_run_prints_the_new_pair_on_stdout_after_the_save(steps, capsys):
	steps.ensure_hub_api_user.return_value = ApiPair("key", "secret")
	with mock.patch.dict("os.environ", DEV, clear=True):
		run.run()
	assert capsys.readouterr().out == "HUB_API_PAIR key secret\n"


def test_run_prints_nothing_on_stdout_when_the_pair_is_kept(steps, capsys):
	with mock.patch.dict("os.environ", DEV, clear=True):
		run.run()
	assert capsys.readouterr().out == ""


def test_run_reports_a_setup_error_in_words_rolls_back_and_exits_1(steps, capsys):
	with (
		mock.patch.dict("os.environ", {**DEV, "BRAND_NAME": ""}, clear=True),
		mock.patch("hub_erp.shared.entry_point.frappe") as frappe,
		pytest.raises(SystemExit) as exit_,
	):
		run.run()
	assert exit_.value.code == 1
	assert "Stopped: BRAND_NAME is empty." in capsys.readouterr().err
	frappe.db.rollback.assert_called_once_with()


def test_run_shows_the_traceback_of_a_failed_step_and_exits_1(steps, capsys):
	steps.apply_brand.side_effect = RuntimeError("File insert failed")
	with (
		mock.patch.dict("os.environ", DEV, clear=True),
		mock.patch("hub_erp.shared.entry_point.frappe") as frappe,
		pytest.raises(SystemExit) as exit_,
	):
		run.run()
	assert exit_.value.code == 1
	assert "RuntimeError: File insert failed" in capsys.readouterr().err
	frappe.db.rollback.assert_called_once_with()
	frappe.set_user.assert_called_once_with("Administrator")
