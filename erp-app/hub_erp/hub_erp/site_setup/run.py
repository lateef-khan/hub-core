"""Brings a site to the state the company app's hooks, `secrets/<env>.env` and `brand/` describe. Safe
to run again.

    bench --site <site> execute hub_erp.site_setup.run.run

The company's site setup script makes the site, installs the apps, and calls this with every setting
in the environment. It runs hub_erp's own steps, then the company app's steps (`hub_erp_setup_steps`),
in the order of "Site setup" (docs/erp-app/site-setup.md). Each step does nothing when the site already has what it
asks for, so a second run changes nothing, and a site that has its apps but never finished the setup
wizard gets the wizard.

Progress goes to stderr. The lines on stdout are a user's new key, when there is one: `HUB_API_PAIR <key> <secret>` for the Hub
API user, `AI_AGENT_PAIR <agent> <key> <secret>` for each AI agent's user, `TRACE_SENDER_PAIR <key> <secret>` for the trace
sender (traces/sender.py). Then `AI_AGENT_KEY <agent> <variable>` for each AI agent, the key line it keeps in
secrets/<env>.env. The last two are always there: `RUN_NOTE_KEY <key>`, the public key Agno checks the site's run notes
with (ai_agents/run_note.py), and `AGNO_SIGNING_KEY <seed>`, Agno's own key for reading the model servers
(ai_settings/agno_key.py). The setup script reads them and writes secrets/<env>.env.
"""

import os
import sys
from collections.abc import Mapping

import frappe

from hub_erp.access.hub_roles import HUB_API_USER as USER
from hub_erp.access.module_access import MAP_KEY, module_map, site_modules, unmapped_modules
from hub_erp.access.module_access import apply_to_all_users as apply_module_access
from hub_erp.ai_agents.agent_list import load_agent_list
from hub_erp.ai_agents.agent_records import sync_agent_records
from hub_erp.ai_agents.agent_users import (
	AGENTS_KEY,
	ensure_agent_users,
	load_agents,
	turn_off_dropped_agents,
)
from hub_erp.ai_agents.first_rights import grant_first_rights, load_first_rights
from hub_erp.ai_agents.identity import key_of
from hub_erp.ai_agents.run_note import public_key_line, site_key
from hub_erp.ai_agents.shared_users import turn_off_shared_users
from hub_erp.ai_agents.types.listed_agent import ListedAgent
from hub_erp.ai_settings.agno_key import agno_key, seed_line
from hub_erp.ask_ai.setup import apply_ask_ai
from hub_erp.branding.apply_brand import apply_brand
from hub_erp.branding.brand import load_brand
from hub_erp.branding.brand_fields import problem_look_warning
from hub_erp.branding.radix import looks_like_problem
from hub_erp.external_apps.app_list import load_external_apps
from hub_erp.external_apps.apply_external_apps import apply_external_apps
from hub_erp.help_menu.help_menu import hide_frappe_help_items
from hub_erp.hub_api.hub_api_user import ensure_hub_api_user, load_known_pair
from hub_erp.hub_api.types.api_pair import ApiPair
from hub_erp.onboarding.onboarding import turn_off_onboarding
from hub_erp.purchasing.apply import apply_purchasing
from hub_erp.s3.bucket import S3_APP, apply_s3_settings, s3_app_installed
from hub_erp.s3.object_acl import install as strip_object_acl
from hub_erp.s3.s3_settings import load_s3_settings
from hub_erp.s3.types.s3_settings import S3Settings
from hub_erp.service.apply import seed_service
from hub_erp.service.desk.apply import apply_service_desk
from hub_erp.service.review.apply import apply_review
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.entry_point import entry_point
from hub_erp.shop.apply import apply_shop
from hub_erp.site_setup.company_settings import load_company_settings
from hub_erp.site_setup.types.new_pairs import NewPairs
from hub_erp.site_setup.wizard import complete_setup_wizard
from hub_erp.traces.bucket import RETENTION_DAYS, apply_traces_retention
from hub_erp.traces.sender import SENDER_USER, ensure_sender, load_sender_pair, sender_on, turn_off_sender

PAIR_MARKER = "HUB_API_PAIR"
AI_AGENT_MARKER = "AI_AGENT_PAIR"
AI_AGENT_KEY_MARKER = "AI_AGENT_KEY"
RUN_NOTE_MARKER = "RUN_NOTE_KEY"
AGNO_KEY_MARKER = "AGNO_SIGNING_KEY"
TRACE_SENDER_MARKER = "TRACE_SENDER_PAIR"
STEPS_KEY = "hub_erp_setup_steps"


@entry_point
def run() -> None:
	"""The `bench execute` entry point. Any failure ends the process with status 1 and no half-done save."""
	pairs = setup_site(os.environ)
	if pairs.hub_api:
		print(f"{PAIR_MARKER} {pairs.hub_api.key} {pairs.hub_api.secret}")
	for agent, pair in pairs.ai_agents.items():
		print(f"{AI_AGENT_MARKER} {agent} {pair.key} {pair.secret}")
	if pairs.trace_sender:
		print(f"{TRACE_SENDER_MARKER} {pairs.trace_sender.key} {pairs.trace_sender.secret}")
	for agent in pairs.agents:
		print(f"{AI_AGENT_KEY_MARKER} {agent} {key_of(agent)}")
	print(f"{RUN_NOTE_MARKER} {public_key_line(site_key())}")
	print(f"{AGNO_KEY_MARKER} {seed_line(agno_key())}")


def setup_site(environ: Mapping[str, str]) -> NewPairs:
	"""Every step, in order, as Administrator. Returns the new key and secret of the Hub API user, of each AI agent's
	user and of the trace sender (a user that kept its pair has none), and every AI agent."""
	company = load_company_settings()
	brand = load_brand(environ)
	external_apps = load_external_apps()
	with_s3 = s3_app_installed()
	s3_settings = load_s3_settings(environ) if with_s3 else None
	known_pair = load_known_pair(environ)
	agent_list = load_agent_list()
	agents = load_agents(environ, [agent.entry.name for agent in agent_list])
	with_sender = sender_on(environ)
	known_sender_pair = load_sender_pair(environ)
	first_rights = load_first_rights(agent_list)
	roles_modules = module_map()
	company_steps = hook_functions(STEPS_KEY)

	strip_object_acl()

	if complete_setup_wizard(company):
		_say(f"Setup wizard: done for {company.company_name}.")
	else:
		_say("Setup wizard: the site finished it already.")
	_say(f"Service: wrote {_names(seed_service())}.")
	_say(f"Onboarding: {'turned off' if turn_off_onboarding() else 'off already'}.")
	_say(f"Purchasing: set the defaults of {_names(apply_purchasing())}.")
	_say(f"Review: made {_names(apply_review())}.")
	_say(f"Service Desk: made {_names(apply_service_desk())}.")
	_say(f"Shop: wrote {_names(apply_shop())}.")
	_say(f"Help menu: hid {_names(hide_frappe_help_items())}.")
	_say(f"Brand: {brand.name}; saved {_names(apply_brand(brand))}.")
	if brand.accent and looks_like_problem(brand.accent):
		_say(problem_look_warning(brand.accent))
	saved = apply_external_apps(external_apps)
	_say(
		f"External apps: {', '.join(app.title for app in external_apps) or 'none'}; {'saved' if saved else 'already set'}."
	)
	pair = ensure_hub_api_user(known_pair)
	_say(f"Hub API user {USER}: {'made a new key' if pair else 'kept its key'}.")
	_say(f"Shared AI users: turned off {_names(turn_off_shared_users())}.")
	agent_pairs = _set_agents(agents, agent_list, first_rights)
	sender_pair = _set_trace_sender(with_sender, known_sender_pair)
	_say(apply_ask_ai(environ, agent_list))
	_set_module_access(roles_modules)
	_set_s3(with_s3, s3_settings)

	for step in company_steps:
		line = step(environ)
		if line:
			_say(line)

	frappe.db.commit()
	return NewPairs(pair, agent_pairs, list(agents or ()), sender_pair)


def _set_agents(
	agents: dict[str, ApiPair | None] | None, agent_list: list[ListedAgent], first_rights: dict
) -> dict[str, ApiPair]:
	if agents is None:
		_say(f"AI agents: no {AGENTS_KEY} given; every agent user is left as it is.")
		return {}

	pairs = ensure_agent_users(agents)
	_say(f"AI agents: {_names(list(agents))}; made a new key for {_names(list(pairs))}.")
	_say(f"AI agents: turned off the users of {_names(turn_off_dropped_agents(agents))}.")
	_say(f"AI agents: gave first rights to {_names(grant_first_rights(first_rights, agents))}.")
	_say(f"AI agents: wrote the AI Agent records of {_names(sync_agent_records(agent_list, agents))}.")
	return pairs


def _set_trace_sender(on: bool, known: ApiPair | None) -> ApiPair | None:
	if not on:
		_say(f"Trace sender {SENDER_USER}: {'turned off' if turn_off_sender() else 'off'}.")
		return None

	pair = ensure_sender(known)
	_say(f"Trace sender {SENDER_USER}: {'made a new key' if pair else 'kept its key'}.")
	return pair


def _set_module_access(roles_modules: dict[str, list[str]]) -> None:
	if not roles_modules:
		_say(f"Module access: no {MAP_KEY} in the company app; every user's modules are left as they are.")
		return

	unmapped = unmapped_modules(site_modules(), roles_modules)
	if unmapped:
		_say(f"Module access: no rule for {_names(unmapped)}; only System Manager sees them.")

	_say(f"Module access: set the blocked modules of {_names(apply_module_access())}.")


def _set_s3(with_s3: bool, s3_settings: S3Settings | None) -> None:
	if not with_s3:
		_say(f"S3: {S3_APP} is not installed; files stay on the site.")
		return

	if s3_settings:
		saved = apply_s3_settings(s3_settings)
		_say(
			f"S3: attachments and daily backups go to bucket {s3_settings.bucket_name}; {'saved' if saved else 'already set'}."
		)
		_say(f"S3: traces stay {RETENTION_DAYS} days in the bucket; {apply_traces_retention()}.")


def _say(line: str) -> None:
	print(line, file=sys.stderr)


def _names(changed: list[str]) -> str:
	return ", ".join(changed) or "nothing"
