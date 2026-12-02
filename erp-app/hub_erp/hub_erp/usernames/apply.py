# License: MIT
"""Gives users the username `username_rule.py` decides, when the company app turns the rule on.

The rule is on when the company app's `hooks.py` sets `hub_erp_first_name_usernames = True`. With it
off, the framework names users its own way (`alan_rice`) and this changes nothing.

`give_username` is the User `before_validate` hook: a new user whose username was not typed gets one.
The framework makes `alan_rice` from the first name in `User.validate`, which runs later and finds the field
filled. `apply_to_all_users` and `split_existing_names` fix the users that exist. hub_erp never runs
them itself: a company that turns the rule on for a site that already has users runs them once, from
a patch of its own app.

Administrator, Guest and the Hub's API user are left alone.
"""

import frappe

from hub_erp.access.hub_roles import HUB_API_USER
from hub_erp.front_door.person_id import STANDARD_USERS
from hub_erp.shared.company_hooks import hook_flag
from hub_erp.usernames.person_name import split_full_name
from hub_erp.usernames.types.named_user import NamedUser
from hub_erp.usernames.username_rule import name_parts, plan_usernames, username_for_new_user

RULE_KEY = "hub_erp_first_name_usernames"
SKIPPED_USERS = (*STANDARD_USERS, HUB_API_USER)


def give_username(user, method=None) -> None:
	"""`doc_events` User `before_validate`. Only for a new user with no username: one typed by hand stays."""
	if not hook_flag(RULE_KEY):
		return
	if not user.is_new() or user.username or user.name in SKIPPED_USERS:
		return
	first, last = name_parts(user.first_name, user.last_name)
	if not first:
		return
	taken = frappe.get_all("User", filters={"username": ["is", "set"]}, pluck="username")
	user.username = username_for_new_user(first, last, taken)


def _users() -> list:
	"""Every user the rule covers, oldest first."""
	return frappe.get_all(
		"User",
		filters={"name": ["not in", SKIPPED_USERS]},
		fields=["name", "first_name", "last_name", "username"],
		order_by="creation asc, name asc",
	)


def split_existing_names() -> list[str]:
	"""Splits first_name into first_name and last_name for each user whose last_name is empty and whose
	first_name has a space (a whole name put in first_name, as an import may do). Returns the users it
	changed."""
	changed = []
	for row in _users():
		if (row.last_name or "").strip() or len((row.first_name or "").split()) < 2:
			continue
		first_name, last_name = split_full_name(row.first_name)
		frappe.db.set_value(
			"User", row.name, {"first_name": first_name, "last_name": last_name}, update_modified=False
		)
		changed.append(row.name)
	return sorted(changed)


def apply_to_all_users() -> dict[str, str]:
	"""Sets every user's username by the rule. Returns {user: new username} for the users it changed."""
	rows = _users()
	reserved = frappe.get_all(
		"User", filters={"name": ["in", SKIPPED_USERS], "username": ["is", "set"]}, pluck="username"
	)
	named = [NamedUser(r.name, *name_parts(r.first_name, r.last_name)) for r in rows]
	reserved += [r.username for r, n in zip(rows, named) if not n.first and r.username]
	plan = plan_usernames(named, reserved)
	current = {r.name: r.username for r in rows}
	changed = {user: username for user, username in plan.items() if current[user] != username}
	# Username is unique. Clear first, so one user's new name never meets another's old one.
	for user in changed:
		frappe.db.set_value("User", user, "username", None, update_modified=False)
	for user, username in changed.items():
		frappe.db.set_value("User", user, "username", username, update_modified=False)
	return changed
