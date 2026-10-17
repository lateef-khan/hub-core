# License: MIT
"""What the Hub's API user may do.

It makes, finds and turns off ERPNext users, and nothing else: its one role may read, create and
change User documents at level 0, and read them at level 1. The role has no desk access.

Level 1 read is there because the User `roles` table is a level 1 field: without it the API
returns an empty roles list for every user, and the Desk sweep sees nobody as Support Team. It also
shows the other level 1 fields of User, such as `api_key` and `reset_password_key`. Password fields
are never returned. A read of the roles table alone is later work.
"""

ROLE = "Hub User Manager"
USER = "hub-api@erp.invalid"

# On User, one permission row for each level: the rights that are on. Every other right is off.
RIGHTS_BY_LEVEL = {
	0: {"read": 1, "write": 1, "create": 1},
	1: {"read": 1},
}
# Every right of a permission row.
ALL_RIGHTS = (
	"select",
	"read",
	"write",
	"create",
	"delete",
	"submit",
	"cancel",
	"amend",
	"mask",
	"report",
	"export",
	"import",
	"share",
	"print",
	"email",
	"impersonate",
	"if_owner",
)


def wanted_rights(permlevel: int) -> dict[str, int]:
	"""Every right of the role's permission row at `permlevel`, on or off."""
	return dict.fromkeys(ALL_RIGHTS, 0) | RIGHTS_BY_LEVEL[permlevel]
