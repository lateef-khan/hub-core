# License: MIT
"""Hub Core's own roles, their service users, and what each role may do. They are not company choices
(`choices.py`): Hub Core's code is built around them.

Each run sets a role's desk access and its rights again, so a change made by hand to them does not last.

The Hub's API user, `Hub User Manager`. It makes, finds and turns off ERPNext users, and nothing else: its one role may
read, create and change User documents at level 0, and read them at level 1. Level 1 read is there because the User
`roles` table is a level 1 field: without it the API returns an empty roles list for every user, and the Desk sweep sees
nobody as Support Team. It also shows the other level 1 fields of User, such as `api_key` and `reset_password_key`.
Password fields are never returned. A read of the roles table alone is later work. Any other row of the role is deleted.

Each AI agent has its own user and role (`ai_agents/`), which are not Hub Core's own roles.
"""

from types import MappingProxyType

from hub_erp.access.rights import keep_only
from hub_erp.access.roles import ensure_own_role

HUB_API_ROLE = "Hub User Manager"
HUB_API_USER = "hub-api@erp.invalid"

# Read-only: a module-level table no caller may change in place.
READ_WRITE_AND_CREATE = MappingProxyType({"read": 1, "write": 1, "create": 1})
READ = MappingProxyType({"read": 1})

# On User, one permission row for each level: the rights that are on. Every other right is off.
HUB_API_RIGHTS = {0: READ_WRITE_AND_CREATE, 1: READ}


def ensure_hub_api_role() -> None:
	"""Makes the Hub API user's role, with no desk access, and gives it its permission rows on User."""
	ensure_own_role(HUB_API_ROLE, desk_access=False)
	keep_only("User", HUB_API_ROLE, HUB_API_RIGHTS)
