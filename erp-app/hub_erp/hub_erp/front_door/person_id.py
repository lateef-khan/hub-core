# License: MIT
"""Every ERP user carries a Person id: a UUID in the user's `frappe` Social Logins row.

The framework's own OAuth server sends that row's `userid` as the `sub` of the ID token it gives the Hub
(`frappe/oauth.py` `get_userinfo`), and the Hub keys a Person by it: its ERP sign-in refuses a `sub`
that is not a UUID. The framework fills a missing row with a 39-character hash in `User.validate`; this hook
runs first and writes a UUID instead. A company app that imports people may write each one's old
UUID into the row first, so their records keep their owner. A user made before this app holds
the framework's hash; `give_every_user_a_person_id` swaps it for a UUID.
"""

import uuid

import frappe

STANDARD_USERS = ("Administrator", "Guest")


def is_person_id(userid: str | None) -> bool:
	try:
		uuid.UUID(userid)
	except TypeError, ValueError, AttributeError:
		return False
	return True


def give_person_id(user, method=None) -> None:
	"""`doc_events` User `before_validate`."""
	if user.name in STANDARD_USERS or is_person_id(user.get_social_login_userid("frappe")):
		return
	user.set_social_login_userid("frappe", str(uuid.uuid4()))


def give_every_user_a_person_id() -> list[str]:
	"""Writes a UUID into each `frappe` row that holds something else. Returns the users it changed."""
	rows = frappe.get_all(
		"User Social Login",
		filters={"parenttype": "User", "provider": "frappe", "parent": ["not in", STANDARD_USERS]},
		fields=["name", "parent", "userid"],
	)
	changed = []
	for row in rows:
		if not is_person_id(row.userid):
			frappe.db.set_value("User Social Login", row.name, "userid", str(uuid.uuid4()))
			changed.append(row.parent)
	return sorted(changed)
