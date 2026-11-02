# License: MIT
"""Brings a site to the state the company app's hooks, `secrets/<env>.env` and `brand/` describe. Safe
to run again.

    bench --site <site> execute hub_erp.site_setup.run.run

The company's site setup script makes the site, installs the apps, and calls this with every setting
in the environment. It runs hub_erp's own steps, then the company app's steps (`hub_erp_setup_steps`),
in the order of "Site setup" (docs/site-setup.md). Each step does nothing when the site already has what it
asks for, so a second run changes nothing, and a site that has its apps but never finished the setup
wizard gets the wizard.

Progress goes to stderr. The one line on stdout is the Hub API user's new key, when there is one:
`HUB_API_PAIR <key> <secret>`. The setup script reads it and writes it into secrets/<env>.env.
"""

import os
import sys
from collections.abc import Mapping

import frappe

from hub_erp.branding.apply_brand import apply_brand
from hub_erp.branding.brand import load_brand
from hub_erp.external_apps.app_list import load_external_apps
from hub_erp.external_apps.apply_external_apps import apply_external_apps
from hub_erp.help_menu.help_menu import hide_frappe_help_items
from hub_erp.hub_api.hub_api_user import ensure_hub_api_user, load_known_pair
from hub_erp.hub_api.rights import USER
from hub_erp.hub_api.types.api_pair import ApiPair
from hub_erp.module_access.apply import MAP_KEY, module_map, site_modules, unmapped_modules
from hub_erp.module_access.apply import apply_to_all_users as apply_module_access
from hub_erp.onboarding.onboarding import turn_off_onboarding
from hub_erp.purchasing.apply import apply_purchasing
from hub_erp.s3.bucket import S3_APP, apply_s3_settings, s3_app_installed
from hub_erp.s3.object_acl import install as strip_object_acl
from hub_erp.s3.s3_settings import load_s3_settings
from hub_erp.service.apply import seed_service
from hub_erp.shared.company_hooks import hook_functions
from hub_erp.shared.entry_point import entry_point
from hub_erp.shop.apply import apply_shop
from hub_erp.site_setup.company_settings import load_company_settings
from hub_erp.site_setup.wizard import complete_setup_wizard

PAIR_MARKER = "HUB_API_PAIR"
# The company app's own steps: dotted paths of functions that take the environment and return a line
# for the log, or None. They run after hub_erp's steps, in install order, then in the app's own order.
STEPS_KEY = "hub_erp_setup_steps"


@entry_point
def run() -> None:
	"""The `bench execute` entry point. Any failure ends the process with status 1 and no half-done save."""
	pair = setup_site(os.environ)
	if pair:
		print(f"{PAIR_MARKER} {pair.key} {pair.secret}")


def setup_site(environ: Mapping[str, str]) -> ApiPair | None:
	"""Every step, in order, as Administrator. Returns the Hub API user's new key and secret, or None
	when it kept its pair."""
	# Read and check every setting before the first change, so a typo in secrets/<env>.env or in the
	# company app's hooks costs nothing.
	company = load_company_settings()
	brand = load_brand(environ)
	external_apps = load_external_apps()
	with_s3 = s3_app_installed()
	s3_settings = load_s3_settings(environ) if with_s3 else None
	known_pair = load_known_pair(environ)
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
	_say(f"Shop: wrote {_names(apply_shop())}.")
	_say(f"Help menu: hid {_names(hide_frappe_help_items())}.")
	_say(f"Brand: {brand.name}; saved {_names(apply_brand(brand))}.")
	saved = apply_external_apps(external_apps)
	_say(
		f"External apps: {', '.join(app.title for app in external_apps) or 'none'}; {'saved' if saved else 'already set'}."
	)
	pair = ensure_hub_api_user(known_pair)
	_say(f"Hub API user {USER}: {'made a new key' if pair else 'kept its key'}.")
	if roles_modules:
		unmapped = unmapped_modules(site_modules(), roles_modules)
		if unmapped:
			_say(f"Module access: no rule for {_names(unmapped)}; only System Manager sees them.")
		_say(f"Module access: set the blocked modules of {_names(apply_module_access())}.")
	else:
		_say(f"Module access: no {MAP_KEY} in the company app; every user's modules are left as they are.")
	if not with_s3:
		_say(f"S3: {S3_APP} is not installed; files stay on the site.")
	elif s3_settings:
		saved = apply_s3_settings(s3_settings)
		_say(
			f"S3: attachments and daily backups go to bucket {s3_settings.bucket_name}; {'saved' if saved else 'already set'}."
		)
	for step in company_steps:
		line = step(environ)
		if line:
			_say(line)

	# The new pair must be on disk before the setup script writes it to secrets/<env>.env.
	frappe.db.commit()
	return pair


def _say(line: str) -> None:
	print(line, file=sys.stderr)


def _names(changed: list[str]) -> str:
	return ", ".join(changed) or "nothing"
