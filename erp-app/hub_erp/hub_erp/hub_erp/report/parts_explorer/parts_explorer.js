// License: MIT
// Parts Explorer: the parts of a BOM, or of an Item Group, with stock, a tree, and the filters of other apps.
// The filters other apps add come from `frappe.boot.hub_erp_parts_filters` (hub_erp_parts_filters hook).
// With a BOM and "Compare with", the grid shows what changed from the second BOM to the first: a Change column,
// the added, removed and changed lines in colour, and a chip for each kind that filters the grid.

const PARTS_EXPLORER = "Parts Explorer";
const PREVIOUS_BOM = "hub_erp.parts_explorer.api.previous_bom";
const SEARCH_BOMS = "hub_erp.parts_explorer.api.search_boms";
// The stock columns of a removed line stay plain: the stock is still there.
const STOCK_COLUMNS = ["stock", "reserved", "back_order", "available", "on_order"];
const CHANGES = [
	{ kind: "added", sign: "+", label: __("added"), colour: "green" },
	{ kind: "removed", sign: "−", label: __("removed"), colour: "red" },
	{ kind: "changed", sign: "~", label: __("changed"), colour: "yellow" },
];
// Column name of a BOM Item field, where the grid calls it something else.
const FIELD_OF_COLUMN = { bom: "bom_no" };

const link = (route, text) => `<a href="/app/${route}">${text}</a>`;

frappe.query_reports[PARTS_EXPLORER] = {
	filters: [
		{
			fieldname: "bom",
			label: __("BOM"),
			fieldtype: "Link",
			options: "BOM",
			// Item code, item name, BOM number or the day it was made; shows Version, Created and State.
			get_query: () => ({ query: SEARCH_BOMS }),
			// A BOM to compare with was chosen for the BOM it sat beside; for another BOM it starts over.
			on_change: on_bom_change,
		},
		{
			fieldname: "compare_with",
			label: __("Compare with"),
			fieldtype: "Link",
			options: "BOM",
			// The other BOMs of the item of the chosen BOM, newest first.
			get_query: () => ({ query: SEARCH_BOMS, filters: bom_item ? { item: bom_item } : {} }),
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
		{
			fieldname: "show_unchanged",
			label: __("Show unchanged"),
			fieldtype: "Check",
		},
		...(frappe.boot.hub_erp_parts_filters || []),
	],

	onload(report) {
		frappe.dom.set_style(COMPARE_STYLE, "parts-explorer-compare");
		frappe.model.with_doctype("BOM Item");
		report.page.add_inner_button(__("Compare with previous version"), () => compare_with_previous(report));
	},

	after_refresh(report) {
		remember_bom_item(report);
		render_chips(report);
	},

	formatter(value, row, column, data, default_formatter) {
		if (column.fieldname === "actions") {
			return data && data.item_code ? row_actions(data) : "";
		}
		if (column.fieldname === "change") {
			return data ? change_label(data) : "";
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
		return data.change ? mark_change(value, row, column, data, default_formatter) : value;
	},
};

// The item of the chosen BOM, for the Compare with list.
let bom_item = "";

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

function remember_bom_item(report) {
	const bom = report.get_filter_value("bom");
	if (!bom) {
		bom_item = "";
		return Promise.resolve();
	}
	return frappe.db.get_value("BOM", bom, "item").then((r) => (bom_item = (r.message || {}).item || ""));
}

// A BOM to compare with belongs to the BOM it was chosen beside, so a new BOM brings its own previous version.
function on_bom_change(report) {
	const bom = report.get_filter_value("bom");
	const compare = report.get_filter("compare_with");
	if (!bom || !compare.get_value()) {
		report.refresh();
		return;
	}
	// The Compare with list (and its check of the value) holds only BOMs of bom_item, so it must be the new item first.
	Promise.all([frappe.xcall(PREVIOUS_BOM, { bom }), remember_bom_item(report)]).then(([previous]) =>
		set_compare_with(report, previous)
	);
}

function compare_with_previous(report) {
	const bom = report.get_filter_value("bom");
	if (!bom) {
		frappe.msgprint(__("Choose a BOM first."));
		return;
	}
	frappe.xcall(PREVIOUS_BOM, { bom }).then((previous) => {
		if (!previous) {
			frappe.msgprint(
				__("{0} is the first version of its item: there is no earlier BOM to compare it with.", [bom])
			);
		}
		set_compare_with(report, previous);
	});
}

// Sets the filter, then reads the report once (setting it would read it too).
function set_compare_with(report, previous) {
	report._no_refresh = true;
	report
		.get_filter("compare_with")
		.set_value(previous || "")
		.then(() => {
			report._no_refresh = false;
			report.refresh();
		});
}

// Added, removed and changed lines, as a chip each; a click shows only that kind, a second click all again.
function render_chips(report) {
	const $chips = report.$summary.empty();
	const rows = (report.data || []).filter((row) => row && row.change);
	if (!report.get_filter_value("compare_with") || !rows.length) {
		$chips.hide();
		return;
	}
	$chips.append(
		CHANGES.map(({ kind, sign, label, colour }) => {
			const count = rows.filter((row) => row.change === kind).length;
			return $(`<button class="btn btn-xs parts-chip parts-chip-${colour}" data-change="${kind}"></button>`)
				.text(`${sign}${count} ${label}`)
				.prop("disabled", !count)
				.on("click", () => filter_by_change(report, kind));
		})
	).show();
}

// The column filter of the Change column, as if the user had typed in it.
function filter_by_change(report, kind) {
	const datatable = report.datatable;
	const column = datatable.getColumns().find((c) => c.id === "change");
	const input = datatable.header.querySelector(`.dt-filter[data-col-index="${column.colIndex}"]`);
	const clear = input.value === kind;
	input.value = clear ? "" : kind;
	datatable.columnmanager.applyFilter(datatable.columnmanager.getAppliedFilters());
	report.$summary.find(".parts-chip").removeClass("active");
	if (!clear) report.$summary.find(`[data-change="${kind}"]`).addClass("active");
}

function change_label(data) {
	if (!data.change) return "";
	const { sign, label } = CHANGES.find((c) => c.kind === data.change);
	const fields = Object.keys(data.previous || {}).map((name) =>
		__(frappe.meta.get_label("BOM Item", FIELD_OF_COLUMN[name] || name))
	);
	const title = fields.length ? ` title="${frappe.utils.escape_html(fields.join(", "))}"` : "";
	return `<span class="parts-change-label"${title}>${sign} ${frappe.utils.escape_html(label)}</span>`;
}

// Colours the cell: all of an added or a removed line, and the cells of a changed line that changed, which show
// the old value first. A removed line is struck through, except its stock.
function mark_change(value, row, column, data, default_formatter) {
	if (data.change === "changed") {
		if (!(column.fieldname in (data.previous || {}))) return value;
		const was = default_formatter(data.previous[column.fieldname], row, column, data) || "–";
		return `<span class="parts-edited"><span class="parts-was">${was}</span> → ${value}</span>`;
	}
	const struck = data.change === "removed" && !STOCK_COLUMNS.includes(column.fieldname) ? " parts-struck" : "";
	return `<span class="parts-${data.change}${struck}">${value}</span>`;
}

const COMPARE_STYLE = `
	.dt-cell:has(.parts-added) { background: var(--green-50); }
	.dt-cell:has(.parts-removed) { background: var(--red-50); }
	.dt-cell:has(.parts-edited) { background: var(--yellow-50); }
	.parts-edited { white-space: nowrap; }
	.parts-edited:has(div) { display: block; text-align: right; }
	.parts-edited div { display: inline; }
	.parts-struck, .parts-was { text-decoration: line-through; color: var(--text-muted); }
	.report-summary:has(.parts-chip) { display: flex; justify-content: flex-start; gap: var(--margin-sm); padding: var(--padding-sm) 0; }
	.parts-chip { border: 1px solid transparent; }
	.parts-chip-green { background: var(--green-50); color: var(--green-700); }
	.parts-chip-red { background: var(--red-50); color: var(--red-700); }
	.parts-chip-yellow { background: var(--yellow-50); color: var(--yellow-700); }
	.parts-chip.active { border-color: currentColor; font-weight: var(--weight-bold); }
`;
