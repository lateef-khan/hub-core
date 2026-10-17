# License: MIT

from hub_erp.hub_api.rights import wanted_rights


def test_at_level_0_the_role_may_read_write_and_create_and_nothing_else():
	rights = wanted_rights(0)
	assert {right for right, on in rights.items() if on} == {"read", "write", "create"}


def test_at_level_1_the_role_may_read_and_nothing_else():
	rights = wanted_rights(1)
	assert {right for right, on in rights.items() if on} == {"read"}


def test_every_other_right_of_a_permission_row_is_named_and_off():
	# The rights of a DocPerm row in Frappe v16 (frappe/core/doctype/docperm/docperm.json).
	every_right = {
		"select", "read", "write", "create", "delete", "submit", "cancel", "amend",
		"mask", "report", "export", "import", "share", "print", "email", "impersonate", "if_owner",
	}  # fmt: skip
	assert set(wanted_rights(0)) == every_right
	assert set(wanted_rights(1)) == every_right
