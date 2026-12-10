from unittest import mock

import pytest

from hub_erp.ai_agents.types.agent_entry import AgentEntry
from hub_erp.ai_agents.types.agent_list_error import AgentListError
from hub_erp.ai_agents.types.listed_agent import ListedAgent
from hub_erp.external_apps.types.app_list_error import AppListError
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.hub_api.types.api_pair import ApiPair
from hub_erp.service.dealers import seeds as dealer_seeds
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
COMPANY = WizardSettings(
	company_name="Acme Inc",
	company_abbr="AI",
	country="United States",
	currency="USD",
	time_zone="America/Chicago",
	language_code="en",
)
STEPS = (
	"strip_object_acl",
	"complete_setup_wizard",
	"seed_service",
	"turn_off_onboarding",
	"apply_purchasing",
	"apply_review",
	"apply_service_desk",
	"apply_shop",
	"hide_frappe_help_items",
	"apply_brand",
	"apply_external_apps",
	"ensure_hub_api_user",
	"turn_off_shared_users",
	"ensure_agent_users",
	"turn_off_dropped_agents",
	"grant_first_rights",
	"sync_agent_records",
	"turn_off_sender",
	"apply_ask_ai",
	"apply_module_access",
	"apply_s3_settings",
	"apply_traces_retention",
)
READS = (
	"load_company_settings",
	"load_agent_list",
	"load_agents",
	"load_first_rights",
	"load_external_apps",
	"s3_app_installed",
	"module_map",
	"hook_functions",
)


@pytest.fixture
def steps():
	"""Every step is mocked; `calls` records the order they ran in. The company app sets a module map
	and two steps of its own, and the S3 app is installed."""
	calls = mock.Mock()
	with mock.patch.object(run, "frappe") as frappe:
		calls.frappe = frappe
		patches = {
			name: mock.patch.object(run, name)
			for name in (
				*STEPS,
				*READS,
				"ensure_sender",
				"site_modules",
				"unmapped_modules",
				"site_key",
				"public_key_line",
				"agno_key",
				"seed_line",
			)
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
		mocks["load_agents"].return_value = {"guest": None}
		mocks["ensure_agent_users"].return_value = {}
		mocks["ensure_sender"].return_value = None
		mocks["turn_off_sender"].return_value = False
		mocks["load_first_rights"].return_value = {}
		mocks["apply_ask_ai"].return_value = "Ask AI: not connected."
		mocks["public_key_line"].return_value = "ssh-ed25519 AAAA-site"
		mocks["seed_line"].return_value = "AGNO-SEED"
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
	desk = ExternalApp(app_id="desk", title="Desk", url="{hub_url}/x", roles=("Support Team",))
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
	assert "apply_traces_retention" not in _step_names(steps)


def test_without_the_s3_app_the_s3_step_is_skipped_and_its_keys_are_not_read(steps, capsys):
	steps.s3_app_installed.return_value = False
	run.setup_site({**DEV, "S3_BUCKET": "acme-erp"})
	assert "apply_s3_settings" not in _step_names(steps)
	assert "S3: erpnext_s3_integration is not installed" in capsys.readouterr().err


def test_without_a_module_map_no_user_is_touched(steps, capsys):
	steps.module_map.return_value = {}
	run.setup_site(DEV)
	assert "apply_module_access" not in _step_names(steps)
	assert "no hub_erp_module_access in the company app" in capsys.readouterr().err


def test_a_module_the_module_map_has_no_rule_for_is_named_in_the_log(steps, capsys):
	steps.unmapped_modules.return_value = ["Payroll", "Projects"]
	run.setup_site(DEV)
	assert (
		"Module access: no rule for Payroll, Projects; only System Manager sees them.\n"
		in capsys.readouterr().err
	)


def test_a_new_hub_api_pair_is_returned_for_the_setup_script_to_write(steps):
	steps.ensure_hub_api_user.return_value = ApiPair("key", "secret")
	assert run.setup_site(DEV).hub_api == ApiPair("key", "secret")


def test_the_agents_and_their_pairs_in_secrets_are_handed_to_the_ai_agents_step(steps):
	drafter = ListedAgent(
		"acme_custom",
		AgentEntry(name="mail-drafter", module="acme_custom.agents.mail_drafter", kind="workflow"),
	)
	steps.load_agent_list.return_value = [drafter]
	steps.load_agents.return_value = {"mail-drafter": None, "guest": ApiPair("k", "s")}
	steps.ensure_agent_users.return_value = {"mail-drafter": ApiPair("new-key", "new-secret")}
	steps.load_first_rights.return_value = {"guest": {"Spoken Serial": ["read"]}}
	environ = {**DEV, "AI_AGENTS": "guest ERPNEXT_AGENT_AUTH_GUEST"}

	pairs = run.setup_site(environ)

	assert pairs.ai_agents == {"mail-drafter": ApiPair("new-key", "new-secret")}
	assert pairs.agents == ["mail-drafter", "guest"]
	steps.load_agents.assert_called_once_with(environ, ["mail-drafter"])
	steps.load_first_rights.assert_called_once_with([drafter])
	agents = {"mail-drafter": None, "guest": ApiPair("k", "s")}
	steps.ensure_agent_users.assert_called_once_with(agents)
	steps.turn_off_dropped_agents.assert_called_once_with(agents)
	steps.grant_first_rights.assert_called_once_with({"guest": {"Spoken Serial": ["read"]}}, agents)
	steps.sync_agent_records.assert_called_once_with([drafter], agents)


def test_without_an_agent_list_every_agent_user_is_left_as_it_is(steps, capsys):
	steps.load_agents.return_value = None

	assert run.setup_site(DEV).ai_agents == {}

	assert not {
		"ensure_agent_users",
		"turn_off_dropped_agents",
		"grant_first_rights",
		"sync_agent_records",
	} & set(_step_names(steps))
	assert "AI agents: no AI_AGENTS given; every agent user is left as it is.\n" in capsys.readouterr().err


def test_a_bad_agent_list_stops_before_any_step_changes_the_site(steps):
	steps.load_agent_list.side_effect = AgentListError(
		"'helper' in hub_erp_agents of acme_custom has no module."
	)
	with pytest.raises(SetupError, match="has no module"):
		run.setup_site(DEV)
	assert _step_names(steps) == []


def test_a_bad_first_right_stops_before_any_step_changes_the_site(steps):
	steps.load_first_rights.side_effect = SetupError(
		"hub_erp_agent_rights gives the agent guest the right peek"
	)
	with pytest.raises(SetupError, match="peek"):
		run.setup_site(DEV)
	assert _step_names(steps) == []


def test_the_pair_in_secrets_is_handed_to_the_hub_api_step(steps):
	run.setup_site({**DEV, "HUB_API_KEY": "key", "HUB_API_SECRET": "secret"})
	steps.ensure_hub_api_user.assert_called_once_with(ApiPair("key", "secret"))


def test_with_the_erps_alloy_on_the_trace_sender_is_kept_with_the_pair_in_secrets_in_place_of_turned_off(
	steps,
):
	run.setup_site({**DEV, "OTEL_RECEIVER": "true", "OTEL_AUTH": "token key:secret"})

	steps.ensure_sender.assert_called_once_with(ApiPair("key", "secret"))
	assert "turn_off_sender" not in _step_names(steps)


def test_with_the_erps_alloy_off_the_trace_sender_is_turned_off(steps, capsys):
	steps.turn_off_sender.return_value = True

	assert run.setup_site(DEV).trace_sender is None

	steps.ensure_sender.assert_not_called()
	assert "Trace sender hub-traces@erp.invalid: turned off.\n" in capsys.readouterr().err


def test_run_prints_the_trace_senders_new_pair_after_the_save_and_never_in_the_log(steps, capsys):
	steps.ensure_sender.return_value = ApiPair("t-key", "t-secret")
	with mock.patch.dict("os.environ", {**DEV, "OTEL_RECEIVER": "true"}, clear=True):
		run.run()
	captured = capsys.readouterr()
	assert captured.out == (
		"TRACE_SENDER_PAIR t-key t-secret\nAI_AGENT_KEY guest ERPNEXT_AGENT_AUTH_GUEST\nRUN_NOTE_KEY ssh-ed25519 AAAA-site\nAGNO_SIGNING_KEY AGNO-SEED\n"
	)
	assert "secret" not in captured.err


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
	assert capsys.readouterr().out == (
		"HUB_API_PAIR key secret\nAI_AGENT_KEY guest ERPNEXT_AGENT_AUTH_GUEST\nRUN_NOTE_KEY ssh-ed25519 AAAA-site\nAGNO_SIGNING_KEY AGNO-SEED\n"
	)


def test_run_prints_each_agents_new_pair_and_key_line_after_the_save_and_never_in_the_log(steps, capsys):
	steps.load_agents.return_value = {"guest": None, "mail-drafter": None}
	steps.ensure_agent_users.return_value = {
		"guest": ApiPair("g-key", "g-secret"),
		"mail-drafter": ApiPair("m-key", "m-secret"),
	}
	with mock.patch.dict("os.environ", DEV, clear=True):
		run.run()
	captured = capsys.readouterr()
	assert captured.out == (
		"AI_AGENT_PAIR guest g-key g-secret\nAI_AGENT_PAIR mail-drafter m-key m-secret\n"
		"AI_AGENT_KEY guest ERPNEXT_AGENT_AUTH_GUEST\nAI_AGENT_KEY mail-drafter ERPNEXT_AGENT_AUTH_MAIL_DRAFTER\n"
		"RUN_NOTE_KEY ssh-ed25519 AAAA-site\nAGNO_SIGNING_KEY AGNO-SEED\n"
	)
	assert "secret" not in captured.err


def test_run_prints_only_the_key_lines_and_the_run_note_key_on_stdout_when_the_pairs_are_kept(steps, capsys):
	with mock.patch.dict("os.environ", DEV, clear=True):
		run.run()
	assert (
		capsys.readouterr().out
		== "AI_AGENT_KEY guest ERPNEXT_AGENT_AUTH_GUEST\nRUN_NOTE_KEY ssh-ed25519 AAAA-site\nAGNO_SIGNING_KEY AGNO-SEED\n"
	)


def test_run_prints_no_key_line_when_no_agent_list_was_given(steps, capsys):
	steps.load_agents.return_value = None
	with mock.patch.dict("os.environ", DEV, clear=True):
		run.run()
	assert capsys.readouterr().out == "RUN_NOTE_KEY ssh-ed25519 AAAA-site\nAGNO_SIGNING_KEY AGNO-SEED\n"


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


def test_on_a_new_site_the_dealer_group_is_set_after_the_wizard_and_before_the_company_steps(steps):
	site = mock.Mock(wizard_done=False, setting=None)

	def wizard(_settings):
		site.wizard_done = True
		return True

	def seed_dealer_group_on_the_site():
		with mock.patch.object(dealer_seeds, "frappe") as seed_frappe:
			seed_frappe.db.get_value.return_value = None
			seed_frappe.db.exists.return_value = False
			seed_frappe.get_all.return_value = ["All Customer Groups"] if site.wizard_done else []
			seed_frappe.db.set_single_value.side_effect = lambda _doctype, _field, value: setattr(
				site, "setting", value
			)
			return dealer_seeds.seed_dealer_group()

	seen_by_company_step = []

	def company_step(_environ):
		seen_by_company_step.append(site.setting)

	steps.complete_setup_wizard.side_effect = wizard
	steps.seed_service.side_effect = seed_dealer_group_on_the_site
	steps.hook_functions.return_value = [company_step]
	assert seed_dealer_group_on_the_site() == []
	assert site.setting is None

	run.setup_site(DEV)

	assert seen_by_company_step == ["Dealers"]
