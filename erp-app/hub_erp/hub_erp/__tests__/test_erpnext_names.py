# License: MIT
"""Every name hub_erp takes from ERPNext exists in the ERPNext version Hub Core pins.

The other tests put a mock in place of ERPNext (`conftest.py`), and a mock accepts any name, so an import of a name the
pinned ERPNext does not have passes them all and then fails on the site: a Sales Order save raised ImportError. This test
reads the app's own source and holds each name it imports from `erpnext` to a list checked against ERPNext's source.

When it fails on a new name, check that the pinned version of ERPNext (`branch` in the template's erpnext `apps.json`)
has it, with `python -c "import <module>; <module>.<name>"` in a bench on that version, and add it to the list below.
"""

import ast
from pathlib import Path

APP = Path(__file__).parents[1]

# The names the app imports from erpnext, per module, checked on ERPNext v16.50.0 (apps.json).
IN_ERPNEXT_V16_50_0 = {
	"erpnext.accounts.doctype.payment_request.payment_request": {"make_payment_request"},
	"erpnext.buying.doctype.purchase_order.purchase_order": {"make_purchase_invoice"},
	"erpnext.controllers.accounts_controller": {"update_child_qty_rate"},
	"erpnext.controllers.item_variant": {"validate_is_incremental", "validate_item_attribute_value"},
	"erpnext.controllers.sales_and_purchase_return": {"make_return_doc"},
	"erpnext.selling.doctype.sales_order.sales_order": {"make_delivery_note", "make_sales_invoice"},
	"erpnext.setup.doctype.brand.brand": {"get_brand_defaults"},
	"erpnext.setup.doctype.item_group.item_group": {"get_item_group_defaults"},
	"erpnext.stock.doctype.item.item": {"get_item_defaults"},
	"erpnext.stock.doctype.material_request.material_request": {
		"make_purchase_order",
		"make_purchase_orders_by_supplier",
	},
	"erpnext.stock.doctype.pick_list.pick_list": {"create_delivery"},
	"erpnext.stock.doctype.serial_no.serial_no": {"SerialNo"},
	"erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry": {
		"cancel_stock_reservation_entries",
		"get_available_qty_to_reserve",
		"get_sre_reserved_qty_details_for_voucher",
	},
	"erpnext.stock.get_item_details": {
		"get_default_bom",
		"get_price_list_currency_and_exchange_rate",
		"get_price_list_rate",
		"get_price_list_rate_for",
		"insert_item_price",
	},
	"erpnext.stock.reorder_item": {"create_material_request"},
	"erpnext.stock.serial_batch_bundle": {"get_serial_nos"},
	"erpnext.stock.utils": {"get_valid_serial_nos", "scan_barcode"},
}


def erpnext_names_used() -> set[tuple[str, str]]:
	"""(module, name) for each `from erpnext... import name` in the app, and for each `name` read from a module that
	`import erpnext... as alias` holds."""
	used = set()
	for path in APP.rglob("*.py"):
		if "__tests__" in path.parts:
			continue

		tree = ast.parse(path.read_text())
		aliases = {}
		for node in ast.walk(tree):
			if (
				isinstance(node, ast.ImportFrom)
				and node.level == 0
				and (node.module or "").split(".")[0] == "erpnext"
			):
				used.update((node.module, alias.name) for alias in node.names)
			elif isinstance(node, ast.Import):
				aliases.update(
					{
						alias.asname or alias.name: alias.name
						for alias in node.names
						if alias.name.split(".")[0] == "erpnext"
					}
				)

		used.update(
			(aliases[node.value.id], node.attr)
			for node in ast.walk(tree)
			if isinstance(node, ast.Attribute)
			and isinstance(node.value, ast.Name)
			and node.value.id in aliases
		)

	return used


def test_every_name_taken_from_erpnext_is_in_the_pinned_version():
	unknown = sorted(
		f"{module}.{name}"
		for module, name in erpnext_names_used()
		if name not in IN_ERPNEXT_V16_50_0.get(module, ())
	)

	assert unknown == []
