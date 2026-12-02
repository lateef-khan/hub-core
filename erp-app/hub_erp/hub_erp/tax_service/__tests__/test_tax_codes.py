# License: MIT
"""The lookup of an item's tax code: the Item's own Tax Group, else its Item Group's, else the nearest group above
(the ERP's Item Tax inheritance), else no code, which the service answers with its own default."""

from hub_erp.tax_service.tax_codes import GroupNode, tax_code_for

TREE = {
	"All Item Groups": GroupNode(parent=None, tax_group=None),
	"Equipment": GroupNode(parent="All Item Groups", tax_group="General goods"),
	"Treadmills": GroupNode(parent="Equipment", tax_group=None),
	"Parts": GroupNode(parent="All Item Groups", tax_group=None),
	"Services": GroupNode(parent="All Item Groups", tax_group="Labor"),
}
CODES = {"General goods": "P0000000", "Labor": "S0000000", "Named but blank": ""}


def test_the_items_own_tax_group_wins_over_its_item_groups():
	assert tax_code_for("Labor", "Equipment", TREE, CODES) == "S0000000"


def test_an_item_with_no_tax_group_follows_its_item_group():
	assert tax_code_for(None, "Services", TREE, CODES) == "S0000000"


def test_an_item_group_with_none_follows_the_nearest_group_above():
	assert tax_code_for(None, "Treadmills", TREE, CODES) == "P0000000"


def test_an_item_with_no_group_up_the_tree_has_no_code():
	assert tax_code_for(None, "Parts", TREE, CODES) is None


def test_a_tax_group_with_no_code_typed_yet_gives_no_code():
	assert tax_code_for("Named but blank", "Equipment", TREE, CODES) is None


def test_an_item_group_the_tree_does_not_know_gives_no_code():
	assert tax_code_for(None, "Gone", TREE, CODES) is None


def test_a_loop_in_the_tree_ends():
	loop = {"A": GroupNode("B", None), "B": GroupNode("A", None)}

	assert tax_code_for(None, "A", loop, CODES) is None
