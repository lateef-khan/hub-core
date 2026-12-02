# License: MIT
"""Sets each user's blocked modules from their roles, by the company's module map.

The map is the company app's hook key `hub_erp_module_access`: each role, and the modules it shows.
A user sees the union of the modules of all their roles, plus the modules of `All` (the framework's role
for every user), and every other module is blocked for them (`User.block_modules`, which hides it
from the dock, the sidebars, workspaces, desktop icons and dashboards). `System Manager` sees
everything. This is navigation only: roles and DocType permissions stay the lock on the data. With
no map, nothing here changes a user.

A User `validate` hook does it on every save, so the rows save with the user. The framework copies a Role
Profile's roles into `User.roles` in the user's own `validate`, and `Role Profile.on_update` saves every
user on the profile, so a change to a Role Profile reaches the user here too. Module Profile also
writes `block_modules` in that `validate`, before this hook, so the map wins over a Module Profile.

`apply_to_all_users` does the same for the users that exist: site setup runs it, and so does every
`bench migrate` (`after_migrate`), so a change to the map reaches the users on the next update.
"""

from collections.abc import Iterable, Mapping

import frappe
from frappe.utils.modules import get_blockable_module_names

from hub_erp.front_door.person_id import STANDARD_USERS
from hub_erp.shared.company_hooks import hook_map

MAP_KEY = "hub_erp_module_access"
SYSTEM_MANAGER = "System Manager"
# The framework's role for every user. Its modules are the ones every user sees.
EVERY_USER = "All"


def module_map() -> dict[str, list[str]]:
	"""The company's map, {role: modules}, from every app's `hub_erp_module_access`. Empty when none sets it."""
	return hook_map(MAP_KEY)


def blocked_modules(
	user_roles: Iterable[str], all_modules: Iterable[str], roles_modules: Mapping[str, Iterable[str]]
) -> list[str]:
	"""The modules to block for a user who holds `user_roles`, out of `all_modules`, sorted."""
	roles = set(user_roles)
	if SYSTEM_MANAGER in roles:
		return []
	allowed = set(roles_modules.get(EVERY_USER, ())).union(*(roles_modules.get(role, ()) for role in roles))
	return sorted(set(all_modules) - allowed)


def unmapped_modules(all_modules: Iterable[str], roles_modules: Mapping[str, Iterable[str]]) -> list[str]:
	"""The modules that no role in the map names. They are blocked for all but System Manager.

	A module listed under `System Manager` is named, so a module only System Manager should see goes there.
	"""
	return sorted(set(all_modules).difference(*roles_modules.values()))


def site_modules() -> list[str]:
	"""Every module of every installed app, and every custom module."""
	return get_blockable_module_names()


def set_blocked_modules(user, method=None) -> bool:
	"""`doc_events` User `validate`. Returns whether it changed the user's rows."""
	roles_modules = module_map()
	if not roles_modules or user.name in STANDARD_USERS:
		return False
	wanted = blocked_modules((row.role for row in user.roles), site_modules(), roles_modules)
	if wanted == sorted(row.module for row in user.block_modules):
		return False
	user.set("block_modules", [{"module": module} for module in wanted])
	return True


def apply_to_all_users() -> list[str]:
	"""Saves each enabled user whose blocked modules differ from the map. Returns their names.
	Saves nobody when the company sets no map."""
	if not module_map():
		return []
	changed = []
	for name in frappe.get_all(
		"User", filters={"enabled": 1, "name": ["not in", STANDARD_USERS]}, pluck="name"
	):
		user = frappe.get_doc("User", name)
		if set_blocked_modules(user):
			user.save(ignore_permissions=True)
			changed.append(name)
	return sorted(changed)
