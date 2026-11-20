# License: MIT
"""The rights table of Hub Core's own role. It is module-level, so no caller may change it in place."""

import pytest

from hub_erp.access import hub_roles


@pytest.mark.parametrize("level", [0, 1])
def test_one_entry_of_the_rights_table_cannot_be_changed_in_place(level):
	with pytest.raises(TypeError):
		hub_roles.HUB_API_RIGHTS[level]["write"] = 0
