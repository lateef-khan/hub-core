# License: MIT
"""The columns of the grid. The BOM Item fields that are "In List View" come in by themselves, so a field a
company adds to BOM Item (Spirit's Dyaco No.) shows with no code here, and Customize Form turns it off."""

import frappe
from frappe import _

BOM_ITEM = "BOM Item"
BOM = "BOM"
# BOM Item fields the grid already shows in a column of its own.
OWN_FIELDS = {"item_code", "item_name", "qty", "uom", "bom_no"}
# What a BOM Item field becomes in a report column. A type not listed here has no column.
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
		and field.fieldname not in OWN_FIELDS
		and field.fieldtype in COLUMN_TYPES
		and (field.permlevel or 0) in readable
	]


def column(fieldname: str, label: str, fieldtype: str, width: int, options: str | None = None) -> dict:
	return {
		"fieldname": fieldname,
		"label": label,
		"fieldtype": fieldtype,
		"width": width,
		**({"options": options} if options else {}),
	}


def report_columns(fields: list[dict] | None = None, compare: bool = False) -> list[dict]:
	"""Item, Item Name, the BOM Item list view fields, Qty, Status, Item Group, UOM, Brand, the stock columns, the
	counts, BOM, and the Actions column that the report's script fills with links. In a compare, Change comes first:
	its value is `added`, `removed`, `changed` or blank, which the column filter matches."""
	fields = line_fields() if fields is None else fields
	own = {
		"change",
		"item_code",
		"item_name",
		"qty",
		"status",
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
		"actions",
	}
	fields = [field for field in fields if field["fieldname"] not in own]
	money = [field for field in fields if field["fieldtype"] == "Currency"]
	others = [field for field in fields if field["fieldtype"] != "Currency"]
	return [
		*([column("change", _("Change"), "Data", 100)] if compare else []),
		column("item_code", _("Item"), "Link", 160, "Item"),
		column("item_name", _("Item Name"), "Data", 220),
		*(column(f["fieldname"], f["label"], f["fieldtype"], 110, f["options"]) for f in others),
		column("qty", _("Qty"), "Float", 130 if compare else 80),
		column("status", _("Status"), "Data", 90),
		column("item_group", _("Item Group"), "Link", 140, "Item Group"),
		column("uom", _("UOM"), "Link", 80, "UOM"),
		column("brand", _("Brand"), "Link", 110, "Brand"),
		column("stock", _("Stock"), "Float", 90),
		column("reserved", _("Reserved"), "Float", 90),
		column("back_order", _("Back Order"), "Float", 100),
		column("available", _("Available"), "Float", 90),
		column("on_order", _("On Order"), "Float", 90),
		column("alternatives", _("Alternatives"), "Int", 100),
		column("attachments", _("Attachments"), "Int", 100),
		column("bom", _("BOM"), "Link", 170, BOM),
		*(column(f["fieldname"], f["label"], f["fieldtype"], 110, f["options"]) for f in money),
		column("actions", _("Actions"), "Data", 260),
	]
