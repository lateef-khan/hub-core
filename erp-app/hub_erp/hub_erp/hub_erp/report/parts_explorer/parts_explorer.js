// License: MIT
// Parts Explorer: the parts of a BOM, or of an Item Group, with stock, a tree, and the filters of other apps.
// The filters other apps add come from `frappe.boot.hub_erp_parts_filters` (hub_erp_parts_filters hook).

const PARTS_EXPLORER = "Parts Explorer";

const link = (route, text) => `<a href="/app/${route}">${text}</a>`;

frappe.query_reports[PARTS_EXPLORER] = {
	filters: [
		{
			fieldname: "bom",
			label: __("BOM"),
			fieldtype: "Link",
			options: "BOM",
			// Item code, item name, BOM number or the day it was made; shows Version, Created and State.
			get_query: () => ({ query: "hub_erp.parts_explorer.api.search_boms" }),
		},
		{
			fieldname: "item_group",
			label: __("Item Group"),
			fieldtype: "Link",
			options: "Item Group",
		},
		{
			fieldname: "warehouse",
			label: __("Warehouse"),
			fieldtype: "Link",
			options: "Warehouse",
		},
		{
			fieldname: "search",
			label: __("Search"),
			fieldtype: "Data",
		},
		{
			fieldname: "show_disabled",
			label: __("Show disabled"),
			fieldtype: "Check",
		},
		...(frappe.boot.hub_erp_parts_filters || []),
	],

	formatter(value, row, column, data, default_formatter) {
		if (column.fieldname === "actions") {
			return data && data.item_code ? row_actions(data) : "";
		}
		value = default_formatter(value, row, column, data);
		if (!data) {
			return value;
		}
		if (data.kind === "alternative" && column.fieldname === "item_code") {
			value = `<span class="text-muted">⇄</span> ${value}`;
		}
		if (column.fieldname === "back_order" && data.back_order > 0) {
			value = `<span style="color: var(--red-500)">${value}</span>`;
		}
		if (column.fieldname === "available" && data.available < 0) {
			value = `<span style="color: var(--red-500)">${value}</span>`;
		}
		return value;
	},
};

// Open Item, Where used, Stock Ledger and Open orders are ERPNext's own screens; Open BOM is the BOM column.
// Open orders is the Sales Order list with the item and "not fully delivered" filters: Sales Order Analysis has no
// filter for an item. The same view as Reserved Qty counts.
function row_actions(data) {
	const item = encodeURIComponent(data.item_code);
	return [
		link(`item/${item}`, __("Open Item")),
		link(`query-report/Item%20Where%20Used?item=${item}`, __("Where used")),
		link(`query-report/Stock%20Ledger?item_code=${item}`, __("Stock ledger")),
		link(`sales-order?item_code=${item}&docstatus=1&per_delivered=${encodeURIComponent('["<",100]')}`, __("Open orders")),
	].join(" · ");
}
