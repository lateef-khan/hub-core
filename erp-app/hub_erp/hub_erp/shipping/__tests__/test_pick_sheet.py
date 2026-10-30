# License: MIT

import re

import jinja2

from hub_erp.shipping import pick_sheet as module


class Line:
	def __init__(self, item_code, warehouse, qty, order="SO-1"):
		self.item_code, self.warehouse, self.qty = item_code, warehouse, qty
		self.item_name, self.uom, self.against_sales_order = f"{item_code} name", "Nos", order

	def get_formatted(self, field, doc):
		return f"{getattr(self, field):.2f}"


class Note:
	name = "MAT-DN-0001"
	customer = "CUST-1"
	customer_name = "Ann & Bo <Shop>"


def render(lines):
	note = Note()
	note.items = lines
	# Frappe's print environment does not autoescape, so the template must.
	return jinja2.Environment(autoescape=False).from_string(module.HTML).render(doc=note)


def cells(html):
	"""The warehouse and item of each line of the lines table."""
	body = html.split("<tbody>")[1]
	return re.findall(r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>", body)


def test_the_lines_go_bin_by_bin_with_a_line_with_no_warehouse_last():
	html = render(
		[
			Line("NUT", "Bin B", 2),
			Line("FITTING", None, 1),
			Line("BOLT", "Bin A", 4),
			Line("AXLE", "Bin B", 1),
		]
	)
	assert cells(html) == [("Bin A", "BOLT"), ("Bin B", "AXLE"), ("Bin B", "NUT"), ("", "FITTING")]
	assert '<td class="qty">4.00</td>' in html


def test_the_head_names_the_order_once_and_escapes_the_customer():
	html = render([Line("BOLT", "Bin A", 4), Line("NUT", "Bin A", 2)])
	assert "<b>SO-1</b>" in html
	assert "Ann &amp; Bo &lt;Shop&gt;" in html
