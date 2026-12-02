# License: MIT

from unittest import mock

import jinja2
import pytest

from hub_erp.shipping import pick_list_format as module


@pytest.fixture
def site():
	"""A site holding the Print Formats and site defaults the test gives it."""
	with mock.patch.object(module, "frappe") as frappe:
		state = {"docs": {}, "defaults": {}}
		frappe.db.get_default.side_effect = lambda key: state["defaults"].get(key)
		frappe.db.set_default.side_effect = lambda key, value: state["defaults"].__setitem__(key, value)
		frappe.db.exists.side_effect = lambda doctype, name: (doctype, name) in state["docs"]
		frappe.get_doc.side_effect = lambda values: mock.Mock(
			insert=lambda: state["docs"].__setitem__((values["doctype"], values["name"]), values)
		)
		yield state


def render(**doc):
	# The framework's print environment does not autoescape, so the template must. It has `_` (translate) as a global.
	env = jinja2.Environment(autoescape=False)
	env.globals["_"] = lambda text: text
	return env.from_string(module.HTML).render(doc=doc)


def test_a_new_site_gets_a_print_format_for_pick_list(site):
	assert module.apply_pick_list_format() == ["Pick List Barcode"]
	made = site["docs"][("Print Format", "Pick List Barcode")]
	assert (made["doc_type"], made["print_format_type"], made["custom_format"]) == ("Pick List", "Jinja", 1)


# The barcode is drawn by JavaScript, and the default PDF generator (wkhtmltopdf) does not run it, so the PDF has none.
# Chrome runs it, the same as the Pick Sheet format and the site's PDF Generator.
def test_the_format_is_made_for_chrome_so_the_pdf_has_the_barcode(site):
	module.apply_pick_list_format()

	made = site["docs"][("Print Format", "Pick List Barcode")]

	assert made["pdf_generator"] == "chrome"


# Scanning the paper must open the list (`open_by_scan`), so the barcode holds the list's name and nothing else.
def test_the_format_prints_the_name_of_the_list_as_a_barcode():
	html = render(name="STO-PICK-0001", locations=[])
	assert 'data-barcode-value="STO-PICK-0001"' in html


def test_a_name_with_markup_characters_prints_as_text():
	html = render(name="PL <1> & 2", locations=[])
	assert 'data-barcode-value="PL &lt;1&gt; &amp; 2"' in html


def test_the_format_lists_each_line_with_its_bin_part_and_quantity_in_the_order_of_the_list():
	html = render(
		name="STO-PICK-0001",
		locations=[
			{
				"warehouse": "Shelf A1 - SC",
				"item_code": "BOLT",
				"item_name": "Bolt <M8>",
				"stock_qty": 4.0,
				"stock_uom": "Nos",
			},
			{"warehouse": None, "item_code": "NUT", "item_name": "Nut", "stock_qty": 2.5, "stock_uom": "Nos"},
		],
	)
	assert "<td>Shelf A1 - SC</td>" in html
	assert "<td>Bolt &lt;M8&gt;</td>" in html
	assert "<td>4 Nos</td>" in html
	assert "<td>2.5 Nos</td>" in html
	assert html.index("BOLT") < html.index("NUT")


def test_the_next_migrate_makes_nothing(site):
	module.apply_pick_list_format()
	assert module.apply_pick_list_format() == []


def test_a_format_a_user_made_first_is_not_replaced(site):
	site["docs"][("Print Format", "Pick List Barcode")] = {"html": "our own format"}
	assert module.apply_pick_list_format() == []
	assert site["docs"][("Print Format", "Pick List Barcode")] == {"html": "our own format"}
