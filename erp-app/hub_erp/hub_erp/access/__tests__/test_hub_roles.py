# License: MIT
"""The rights tables of Hub Core's own roles. Many DocTypes share one rights mapping, so a change made in place
through one DocType's entry would change the rights of every other DocType that shares it."""

import pytest

from hub_erp.access import hub_roles


@pytest.mark.parametrize(
	("table", "key"),
	[(hub_roles.AGENT_RIGHTS, "Issue"), (hub_roles.AGENT_RIGHTS, "Item"), (hub_roles.HUB_API_RIGHTS, 0)],
)
def test_one_entry_of_a_rights_table_cannot_be_changed_in_place(table, key):
	with pytest.raises(TypeError):
		table[key]["write"] = 0
