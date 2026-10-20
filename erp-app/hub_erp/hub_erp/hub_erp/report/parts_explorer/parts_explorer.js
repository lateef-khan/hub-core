// License: MIT
// Parts Explorer: the parts of a BOM, or of an Item Group, with stock, a tree, and the filters of other apps.
// The filters other apps add come from `frappe.boot.hub_erp_parts_filters` (hub_erp_parts_filters hook).
// The grid is a part picker (public/js/parts_picker.bundle.js, `hub_erp.parts`): tick parts, then make a Sales
// Order, Material Request or Purchase Order from them. A node of the tree loads when it is opened.

const PARTS_EXPLORER = "Parts Explorer";
const ORDERS = ["Sales Order", "Material Request", "Purchase Order"];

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

	// The picker is loaded when the report opens; a refresh runs this again and adds the buttons again.
	onload(report) {
		frappe.require("parts_picker.bundle.js", () => {
			hub_erp.parts.attach(report, { tray: true, orders: ORDERS });
		});
	},

	// The tick column is on from the first draw, before the picker has loaded; the picker looks after the ticks.
	get_datatable_options(options) {
		return { ...options, checkboxColumn: true, checkedRowStatus: false };
	},

	after_datatable_render(datatable) {
		const picker = frappe.query_report.parts_picker;
		if (picker) picker.render(datatable);
	},

	formatter(value, row, column, data, default_formatter) {
		if (column.fieldname === "actions") {
			return data && data.item_code ? row_actions(data) : "";
		}
		if (data && data.kind === "placeholder") {
			return column.fieldname === "item_name" ? `<span class="text-muted">${__("Loading...")}</span>` : "";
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
