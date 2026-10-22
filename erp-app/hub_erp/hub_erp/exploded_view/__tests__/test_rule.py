# License: MIT

from hub_erp.exploded_view import rule

FIELD = "dyaco_no"


def line(idx, item_code, number, **values):
	return {"name": f"row{idx}", "idx": idx, "item_code": item_code, FIELD: number, **values}


def hotspot(number, x=0):
	return {"callout_number": number, "x": x, "y": 0, "w": 10, "h": 10}


def test_a_hotspot_gets_the_bom_lines_that_carry_its_number():
	joined = rule.join([hotspot("7")], [line(1, "BOLT", "7"), line(2, "NUT", "8")], FIELD)
	assert [found["item_code"] for found in joined[0]["lines"]] == ["BOLT"]


def test_many_callouts_may_share_a_number_and_each_gets_the_lines():
	joined = rule.join([hotspot("95", 1), hotspot("95", 2)], [line(1, "SCREW", "95")], FIELD)
	assert [len(found["lines"]) for found in joined] == [1, 1]


def test_one_number_may_have_several_lines_in_the_boms_order():
	lines = [line(3, "WASHER", "5"), line(1, "BOLT", "5"), line(2, "NUT", "6")]
	joined = rule.join([hotspot("5")], lines, FIELD)
	assert [found["item_code"] for found in joined[0]["lines"]] == ["BOLT", "WASHER"]


def test_a_callout_with_no_line_has_an_empty_list():
	assert rule.join([hotspot("9")], [line(1, "BOLT", "7")], FIELD)[0]["lines"] == []


def test_a_line_with_no_number_is_in_no_group():
	assert rule.lines_by_callout([line(1, "BOLT", None), line(2, "NUT", " ")], FIELD) == {}


def test_a_number_is_compared_as_text_without_the_spaces_around_it():
	joined = rule.join([hotspot(" 95 ")], [line(1, "SCREW", 95)], FIELD)
	assert [found["item_code"] for found in joined[0]["lines"]] == ["SCREW"]


def test_a_number_is_compared_exactly_otherwise():
	assert (
		rule.join([hotspot("95")], [line(1, "SCREW", "95A"), line(2, "BOLT", "095")], FIELD)[0]["lines"] == []
	)


def test_without_a_field_no_hotspot_has_a_line():
	assert rule.join([hotspot("7")], [line(1, "BOLT", "7")], "")[0]["lines"] == []


def test_a_joined_hotspot_keeps_its_own_values_and_a_line_keeps_only_what_the_viewer_needs():
	joined = rule.join(
		[hotspot("7", x=12.5)],
		[
			line(
				1,
				"BOLT",
				"7",
				qty=2,
				uom="Box",
				stock_qty=24,
				stock_uom="Nos",
				item_name="Bolt",
				bom_no=None,
				cost=9,
			)
		],
		FIELD,
	)
	assert joined[0]["x"] == 12.5
	assert joined[0]["lines"] == [
		{
			"name": "row1",
			"idx": 1,
			"item_code": "BOLT",
			"item_name": "Bolt",
			"qty": 2,
			"uom": "Box",
			"stock_qty": 24,
			"stock_uom": "Nos",
			"bom_no": None,
		}
	]


def test_attach_puts_the_lines_of_a_group_under_each_hotspot_that_has_the_number():
	groups = rule.lines_by_callout([line(1, "BOLT", "7"), line(2, "NUT", "8")], FIELD)
	attached = rule.attach([hotspot(" 7 "), hotspot("9")], groups)
	assert [[found["item_code"] for found in spot["lines"]] for spot in attached] == [["BOLT"], []]
