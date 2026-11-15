# License: MIT
"""Brings a site to the state the company app's hooks, `secrets/<env>.env` and `brand/` describe. Safe
to run again.

    bench --site <site> execute hub_erp.site_setup.run.run

The company's site setup script makes the site, installs the apps, and calls this with every setting
in the environment. It runs hub_erp's own steps, then the company app's steps (`hub_erp_setup_steps`),
in the order of "Site setup" (docs/site-setup.md). Each step does nothing when the site already has what it
asks for, so a second run changes nothing, and a site that has its apps but never finished the setup
wizard gets the wizard.

Progress goes to stderr. The lines on stdout are a user's new key, when there is one: `HUB_API_PAIR <key> <secret>` for the Hub
API user, `AI_READER_PAIR <key> <secret>` for the AI reader user. The setup script reads them and writes
them into secrets/<env>.env.
"""

import os
import sys
from collections.abc import Mapping

import frappe

from hub_erp.access.agent.apply import apply_agent_access
from hub_erp.access.hub_roles import AI_READER_USER
from hub_erp.access.hub_roles import HUB_API_USER as USER
from hub_erp.access.module_access import MAP_KEY, module_map, site_modules, unmapped_modules
from hub_erp.access.module_access import apply_to_all_users as apply_module_access
from hub_erp.ai_reader.ai_reader_user import ensure_ai_reader_user
from hub_erp.ai_reader.ai_reader_user import load_known_pair as load_ai_reader_pair
from hub_erp.branding.apply_brand import apply_brand
from hub_erp.branding.brand import load_brand
from hub_erp.external_apps.app_list import load_external_apps
from hub_erp.external_apps.apply_external_apps import apply_external_apps
from hub_erp.help_menu.help_menu import hide_frappe_help_items
from hub_erp.hub_api.hub_api_user import ensure_hub_api_user, load_known_pair
from hub_erp.onboarding.onboarding import turn_off_onboarding
from hub_erp.purchasing.apply import apply_purchasing
from hub_erp.s3.bucket import S3_APP, apply_s3_settings, s3_app_installed
from hub_erp.s3.object_acl import install as strip_object_acl
from hub_erp.s3.s3_settings import load_s3_settings
from hub_erp.s3.types.s3_settings import S3Settings
from hub_erp.service.apply import seed_service
from hub_erp.service.desk.apply import apply_service_desk
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.entry_point import entry_point
from hub_erp.shop.apply import apply_shop
from hub_erp.site_setup.company_settings import load_company_settings
from hub_erp.site_setup.types.new_pairs import NewPairs
from hub_erp.site_setup.wizard import complete_setup_wizard

PAIR_MARKER = "HUB_API_PAIR"
AI_READER_MARKER = "AI_READER_PAIR"
# The company app's own steps: dotted paths of functions that take the environment and return a line
# for the log, or None. They run after hub_erp's steps, in install order, then in the app's own order.
STEPS_KEY = "hub_erp_setup_steps"


@entry_point
def run() -> None:
	"""The `bench execute` entry point. Any failure ends the process with status 1 and no half-done save."""
	pairs = setup_site(os.environ)
	if pairs.hub_api:
		print(f"{PAIR_MARKER} {pairs.hub_api.key} {pairs.hub_api.secret}")
	if pairs.ai_reader:
		print(f"{AI_READER_MARKER} {pairs.ai_reader.key} {pairs.ai_reader.secret}")


def setup_site(environ: Mapping[str, str]) -> NewPairs:
	"""Every step, in order, as Administrator. Returns the new key and secret of the Hub API user and of the
	AI reader user; a user that kept its pair has None."""
	# Read and check every setting before the first change, so a typo in secrets/<env>.env or in the
	# company app's hooks costs nothing.
	company = load_company_settings()
	brand = load_brand(environ)
	external_apps = load_external_apps()
	with_s3 = s3_app_installed()
	s3_settings = load_s3_settings(environ) if with_s3 else None
	known_pair = load_known_pair(environ)
	known_ai_reader_pair = load_ai_reader_pair(environ)
	roles_modules = module_map()
	company_steps = hook_functions(STEPS_KEY)

	# `bench execute` runs no before_request or before_job hook, so this runs its install here.
	strip_object_acl()

	if complete_setup_wizard(company):
		_say(f"Setup wizard: done for {company.company_name}.")
	else:
		_say("Setup wizard: the site finished it already.")
	# The seeds that hang under what the wizard makes (the root Customer Group, the root Supplier Group, the
	# Item Group "Services") run here once, not in `after_install`, which runs before the wizard on a new site.
	_say(f"Service: wrote {_names(seed_service())}.")
	_say(f"Onboarding: {'turned off' if turn_off_onboarding() else 'off already'}.")
	_say(f"Purchasing: set the defaults of {_names(apply_purchasing())}.")
	_say(f"Agent access: made {_names(apply_agent_access())}.")
	_say(f"Service Desk: made {_names(apply_service_desk())}.")
	_say(f"Shop: wrote {_names(apply_shop())}.")
	_say(f"Help menu: hid {_names(hide_frappe_help_items())}.")
	_say(f"Brand: {brand.name}; saved {_names(apply_brand(brand))}.")
	saved = apply_external_apps(external_apps)
	_say(
		f"External apps: {', '.join(app.title for app in external_apps) or 'none'}; {'saved' if saved else 'already set'}."
	)
	pair = ensure_hub_api_user(known_pair)
	_say(f"Hub API user {USER}: {'made a new key' if pair else 'kept its key'}.")
	ai_reader_pair = ensure_ai_reader_user(known_ai_reader_pair)
	_say(f"AI reader user {AI_READER_USER}: {'made a new key' if ai_reader_pair else 'kept its key'}.")
	_set_module_access(roles_modules)
	_set_s3(with_s3, s3_settings)

	for step in company_steps:
		line = step(environ)
		if line:
			_say(line)

	# The new pairs must be on disk before the setup script writes them to secrets/<env>.env.
	frappe.db.commit()
	return NewPairs(pair, ai_reader_pair)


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


def _say(line: str) -> None:
	print(line, file=sys.stderr)


def _names(changed: list[str]) -> str:
	return ", ".join(changed) or "nothing"
