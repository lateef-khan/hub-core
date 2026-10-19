# License: MIT

from datetime import date, datetime
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from hub_erp.purchasing.po_excel import BLANK_TEMPLATE, build_po_excel
from hub_erp.purchasing.types.po_sheet import PoLine, PoSheet
from hub_erp.purchasing.types.send_error import SendError

SHEET = PoSheet(
	po="PUR-ORD-2026-00007",
	po_date=date(2026, 10, 18),
	supplier="Dyaco International",
	lines=(
		PoLine("MOTOR-1", "DY-4471", "Drive motor 2.5HP", "Motor 2.5HP", 20.0, "Nos", date(2026, 11, 30)),
		PoLine("BELT-9", "DY-9", "", "Running belt", 5.0, "Box", None),
	),
)
# The blank template's header row, as the owner gave it.
BLANK_HEADERS = [
	"PO",
	"PO Date",
	"Supplier",
	"Item Code",
	"Supplier Part No",
	"Supplier Part Name",
	"Item Name",
	"Qty",
	"UOM",
	"Required By",
]


def _template(*rows) -> bytes:
	workbook = Workbook()
	for row in rows:
		workbook.active.append(list(row))
	output = BytesIO()
	workbook.save(output)
	return output.getvalue()


def _rows(excel: bytes) -> list[list]:
	return [list(row) for row in load_workbook(BytesIO(excel)).worksheets[0].iter_rows(values_only=True)]


def test_the_blank_template_has_the_owners_header_row_and_no_price_column():
	assert _rows(BLANK_TEMPLATE.read_bytes())[0] == BLANK_HEADERS


def test_a_line_per_row_lands_under_the_blank_templates_headers():
	rows = _rows(build_po_excel(BLANK_TEMPLATE.read_bytes(), SHEET))
	assert rows[1] == [
		"PUR-ORD-2026-00007",
		datetime(2026, 10, 18),
		"Dyaco International",
		"MOTOR-1",
		"DY-4471",
		"Drive motor 2.5HP",
		"Motor 2.5HP",
		20,
		"Nos",
		datetime(2026, 11, 30),
	]
	assert rows[2][3:9] == ["BELT-9", "DY-9", None, "Running belt", 5, "Box"]
	assert rows[2][9] is None


def test_columns_in_another_order_get_their_values_and_unknown_and_rate_columns_stay_empty():
	template = _template(["  item NAME ", "Rate", "QTY", "Warehouse Colour", "po", "Amount"])
	rows = _rows(build_po_excel(template, SHEET))
	assert rows[0] == ["  item NAME ", "Rate", "QTY", "Warehouse Colour", "po", "Amount"]
	assert rows[1] == ["Motor 2.5HP", None, 20, None, "PUR-ORD-2026-00007", None]
	assert rows[2] == ["Running belt", None, 5, None, "PUR-ORD-2026-00007", None]


def test_rows_go_under_the_header_row_when_the_template_has_title_rows_above_it():
	template = _template(["Purchase order for the supplier"], [], ["Item Code", "Qty"])
	rows = _rows(build_po_excel(template, SHEET))
	assert rows[0] == ["Purchase order for the supplier", None]
	assert rows[2] == ["Item Code", "Qty"]
	assert rows[3] == ["MOTOR-1", 20]
	assert rows[4] == ["BELT-9", 5]


def test_a_file_that_is_not_an_xlsx_is_refused():
	with pytest.raises(SendError, match="not a readable .xlsx"):
		build_po_excel(b"not an excel file", SHEET)


def test_a_template_with_no_known_header_is_refused_and_names_the_columns():
	with pytest.raises(SendError, match="Supplier Part No"):
		build_po_excel(_template(["Colour", "Size"]), SHEET)
