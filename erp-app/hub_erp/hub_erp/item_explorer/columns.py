# License: MIT
"""The columns of the grid. The BOM Item fields that are "In List View" come in by themselves, so a field a
company adds to BOM Item (Spirit's Dyaco No.) shows with no code here, and Customize Form turns it off. A company's
money columns (`prices.py`) come right after Qty."""

import frappe
from frappe import _

from hub_erp.item_explorer.prices import PriceColumn, readable_columns

BOM_ITEM = "BOM Item"
BOM = "BOM"
# BOM Item fields the grid already shows in a column of its own.
OWN_FIELDS = {"item_code", "item_name", "qty", "uom", "bom_no"}
# BOM Item fields the generic grid leaves out though they are in the list view: a BOM line's price is not a part's
# price. A company shows its own prices with the money columns of the settings (`prices.py`).
LEFT_OUT_FIELDS = {"rate", "amount"}
# What a BOM Item field becomes in a grid column. A type not listed here has no column.
COLUMN_TYPES = {
	"Data": "Data",
	"Link": "Link",
	"Int": "Int",
	"Float": "Float",
	"Currency": "Currency",
	"Percent": "Percent",
	"Check": "Check",
	"Date": "Date",
	"Datetime": "Datetime",
	"Select": "Data",
	"Small Text": "Data",
	"Text": "Data",
	"Long Text": "Data",
	"Read Only": "Data",
}


def line_fields() -> list[dict]:
	"""The BOM Item fields in the list view that this user may read, as `{fieldname, label, fieldtype, options}`."""
	meta = frappe.get_meta(BOM_ITEM)
	readable = set(meta.get_permlevel_access("read", parenttype=BOM))
	return [
		{
			"fieldname": field.fieldname,
			"label": _(field.label),
			"fieldtype": COLUMN_TYPES[field.fieldtype],
			"options": field.options if field.fieldtype == "Link" else None,
		}
		for field in meta.fields
		if field.in_list_view
		and not field.hidden
		and field.fieldname not in OWN_FIELDS | LEFT_OUT_FIELDS
		and field.fieldtype in COLUMN_TYPES
		and (field.permlevel or 0) in readable
	]


def filterable_fields(fields: list[dict] | None = None) -> list[str]:
	"""The columns with a filter box under the heading: Item, Item Name, and the text fields of BOM Item."""
	fields = line_fields() if fields is None else fields
	return ["item_code", "item_name", *(f["fieldname"] for f in fields if f["fieldtype"] == "Data")]


def column(
	fieldname: str,
	label: str,
	fieldtype: str,
	width: int,
	options: str | None = None,
	filterable: bool = False,
	currency: str = "",
) -> dict:
	return {
		"fieldname": fieldname,
		"label": label,
		"fieldtype": fieldtype,
		"width": width,
		**({"options": options} if options else {}),
		**({"filterable": True} if filterable else {}),
		**({"currency": currency} if currency else {}),
	}


def grid_columns(
	fields: list[dict] | None = None, compare: bool = False, prices: list[PriceColumn] | None = None
) -> list[dict]:
	"""Item, Item Name, the BOM Item list view fields, Qty, the money columns, Item Group, UOM, Brand, the stock
	columns and Attachments, then the BOM Item currency fields. With `compare`, Change comes first: its value is
	`added`, `removed`, `changed` or blank.

	Item, Item Name and the text fields of BOM Item are `filterable`: the grid puts a box under their heading."""
	fields = line_fields() if fields is None else fields
	prices = readable_columns() if prices is None else prices
	own = {
		"change",
		"item_code",
		"item_name",
		"qty",
		"item_group",
		"uom",
		"brand",
		"stock",
		"reserved",
		"back_order",
		"available",
		"on_order",
		"alternatives",
		"attachments",
		"bom",
	}
	fields = [field for field in fields if field["fieldname"] not in own]
	money = [field for field in fields if field["fieldtype"] == "Currency"]
	others = [field for field in fields if field["fieldtype"] != "Currency"]
	return [
		*([column("change", _("Change"), "Data", 100)] if compare else []),
		column("item_code", _("Item"), "Link", 160, "Item", filterable=True),
		column("item_name", _("Item Name"), "Data", 220, filterable=True),
		*(
			column(f["fieldname"], f["label"], f["fieldtype"], 110, f["options"], f["fieldtype"] == "Data")
			for f in others
		),
		column("qty", _("Qty"), "Float", 80),
		*(column(price.id, price.label, "Currency", 110, currency=price.currency) for price in prices),
		column("item_group", _("Item Group"), "Link", 140, "Item Group"),
		column("uom", _("UOM"), "Link", 80, "UOM"),
		column("brand", _("Brand"), "Link", 110, "Brand"),
		column("stock", _("Stock"), "Float", 90),
		column("reserved", _("Reserved"), "Float", 90),
		column("back_order", _("Back Order"), "Float", 100),
		column("available", _("Available"), "Float", 90),
		column("on_order", _("On Order"), "Float", 90),
		column("attachments", _("Attachments"), "Attachments", 140),
		*(column(f["fieldname"], f["label"], f["fieldtype"], 110, f["options"]) for f in money),
	]
