# License: MIT
"""Builds the Excel that goes to the supplier: the template's header row, then one row per PO line.

The template is the .xlsx in Buying Settings `po_excel_template`, or the blank one hub_erp ships
(`public/files/po_excel_blank.xlsx`). The builder reads the template's first sheet, finds the header row,
and matches each column by its header text (trimmed, case does not matter). A header it does not know
stays empty. No header can make it write a price: there is no rate or amount in the data it is given.
"""

from datetime import date
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from hub_erp.purchasing.types.po_sheet import PoLine, PoSheet
from hub_erp.purchasing.types.send_error import SendError

# The blank template's header row. It is also the list of columns the builder knows.
HEADERS = (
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
)
# The blank template hub_erp ships. It is also served at /assets/hub_erp/files/po_excel_blank.xlsx.
BLANK_TEMPLATE = Path(__file__).resolve().parent.parent / "public" / "files" / "po_excel_blank.xlsx"
DATE_FORMAT = "yyyy-mm-dd"
GENERAL_FORMAT = "General"
# A header row is the first row with a known header, found within these many rows of the top.
HEADER_SEARCH_ROWS = 50


def build_po_excel(template: bytes, sheet: PoSheet) -> bytes:
	"""Returns the .xlsx bytes: `template` with one row per line of `sheet` under its header row."""
	try:
		workbook = load_workbook(BytesIO(template))
	# openpyxl raises many kinds of error for a file that is not an .xlsx.
	except Exception as error:
		raise SendError("The PO Excel template is not a readable .xlsx file. Upload another one.") from error
	worksheet = workbook.worksheets[0]
	header_row = _find_header_row(worksheet)
	columns = {cell.column: _key(cell.value) for cell in worksheet[header_row] if cell.value is not None}
	for offset, line in enumerate(sheet.lines, start=1):
		values = _row_values(sheet, line)
		for column, key in columns.items():
			value = values.get(key)
			if value is None or value == "":
				continue
			cell = worksheet.cell(row=header_row + offset, column=column, value=value)
			if isinstance(value, date) and cell.number_format == GENERAL_FORMAT:
				cell.number_format = DATE_FORMAT
	output = BytesIO()
	workbook.save(output)
	return output.getvalue()


def _find_header_row(worksheet: Worksheet) -> int:
	known = {_key(header) for header in HEADERS}
	for row in worksheet.iter_rows(min_row=1, max_row=HEADER_SEARCH_ROWS):
		if any(_key(cell.value) in known for cell in row):
			return row[0].row
	raise SendError(
		f"The PO Excel template has no header row with a known column. The columns are: {', '.join(HEADERS)}."
	)


def _row_values(sheet: PoSheet, line: PoLine) -> dict[str, object]:
	values = (
		sheet.po,
		sheet.po_date,
		sheet.supplier,
		line.item_code,
		line.supplier_part_no,
		line.supplier_part_name,
		line.item_name,
		line.qty,
		line.uom,
		line.required_by,
	)
	return {_key(header): value for header, value in zip(HEADERS, values, strict=True)}


def _key(header) -> str:
	return str(header).strip().casefold() if header is not None else ""
