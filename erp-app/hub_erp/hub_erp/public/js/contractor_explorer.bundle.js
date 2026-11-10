// License: MIT
// The Contractor Explorer's grid: a Vue app (TanStack Table, Virtual and Query) that the Desk page `contractor-explorer`
// mounts, and that Book visit on a visit (Task) mounts in a dialog to pick the contractor (`pick`). Both use the same
// filter controls (`filterFields`). The grid's parts are the Item Explorer's (explorer_grid/).
import { createApp, reactive, watch } from "vue";
import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import "./explorer_grid/grid.css";
import { showBusy } from "./explorer_grid/busy_button.js";
import ContractorExplorer from "./contractor_explorer/ContractorExplorer.vue";
import { toColumns } from "./contractor_explorer/grid_keys.js";
import { pageSizeFor } from "./explorer_grid/paging.js";
import { SHEET_START_PX } from "./explorer_grid/picks.js";

const API = "hub_erp.service.contractors.api";
// Rows are kept for this long after the grid stops showing them, so going back to filters seen before costs no call.
const KEEP_MS = 30 * 60 * 1000;
// The columns the dialog shows: what the person who books needs to choose. The page shows them all.
const DIALOG_COLUMNS = ["supplier_name", "preferred", "serves_area", "distance", "has_skills", "missing_skills", "left_out", "pricing", "estimate", "skills"];
// The labor pricings of a Supplier (`service/contractors/pricing.py`).
const LABOR_PRICINGS = ["Per hour", "Flat per visit", "Visit fee + per hour"];

// The filter controls, the same on the page and in the dialog. `change` runs when the user changes one.
function filterFields(change) {
	return [
		{
			fieldname: "postal_code",
			label: __("Postal Code"),
			fieldtype: "Data",
			description: __("Of the visit's address"),
			change,
		},
		{
			fieldname: "near",
			label: __("Near"),
			fieldtype: "Data",
			description: __("An address or postal code: the distance is from there"),
			change,
		},
		{ fieldname: "territory", label: __("Territory"), fieldtype: "Link", options: "Territory", change },
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item", description: __("Its skills count"), change },
		{ fieldname: "skill", label: __("Must Have Skill"), fieldtype: "Link", options: "Service Skill", change },
		{
			fieldname: "dealer",
			label: __("Customer"),
			fieldtype: "Link",
			options: "Customer",
			description: __("Its preferred contractors first"),
			change,
		},
		{
			fieldname: "labor_pricing",
			label: __("Labor Pricing"),
			fieldtype: "Select",
			options: ["", ...LABOR_PRICINGS].join("\n"),
			change,
		},
		{ fieldname: "hours", label: __("Hours"), fieldtype: "Float", description: __("Of the visit, for the estimate"), change },
		{ fieldname: "area_only", label: __("Only those who serve the area"), fieldtype: "Check", change },
		{
			fieldname: "rule",
			label: __("Assignment Rule"),
			fieldtype: "Link",
			options: "Assignment Rule",
			// Only the "Offer in Turn" rules to contractors rank; the search reads them for anyone who may open the page.
			get_query: () => ({ query: "hub_erp.service.contractors.api.rule_query" }),
			description: __("Rank by its steps"),
			change,
		},
	];
}

const FILTER_NAMES = filterFields().map((field) => field.fieldname);

// The filters a set of controls holds: `get(fieldname)` reads one.
function readFilters(get) {
	const filters = {};
	for (const name of FILTER_NAMES) {
		const value = get(name);
		filters[name] = typeof value === "boolean" ? Number(value) : value || "";
	}
	return filters;
}

// `host` is an element of its own: Vue empties what it mounts on. `options`: `columns` (the server's), `filters`,
// `pageSize`, `refreshButton` (the page's Refresh button, which spins while the grid loads), and `pickable` (the dialog: a round button on each row and the Picked tray).
function mount(host, options) {
	const store = reactive({
		filters: options.filters || {},
		pageSize: pageSizeFor(options.pageSize),
		columnFilters: {},
		maxPageLength: 0,
		// True while the grid loads rows; the page's Refresh button spins by it.
		busy: false,
		// The contractor picked, by supplier (explorer_grid/picks.js), and whether the Picked tray's sheet is open, and how tall.
		picks: new Map(),
		sheetOpen: false,
		sheetHeight: SHEET_START_PX,
	});
	const queryClient = new QueryClient({
		defaultOptions: { queries: { gcTime: KEEP_MS, refetchOnWindowFocus: false, retry: false } },
	});
	const app = createApp(ContractorExplorer, { store, columns: toColumns(options.columns), pickable: !!options.pickable });
	app.use(VueQueryPlugin, { queryClient });
	app.mount(host);
	const stopSpinning = watch(() => store.busy, (busy) => showBusy(options.refreshButton, busy), { immediate: true });
	return {
		store,
		// The picked contractor's row, or undefined.
		picked: () => [...store.picks.values()][0],
		refresh: () => queryClient.resetQueries({ queryKey: ["contractor-explorer"] }),
		destroy: () => {
			stopSpinning();
			app.unmount();
		},
	};
}

// The explorer in a dialog, opened with `filters` (the visit's postal code, territory, model and dealer, and `task`, the
// visit, whose Required Skills and assignment rule the ranking reads). The primary button calls `onPick(row, dialog)` with the picked contractor's row; "No
// contractor can take it" calls `onNone(dialog)`.
function pick({ title, filters, onPick, onNone }) {
	let grid = null;
	// The filters that are not controls of the dialog, such as the visit, go with every call.
	const fixed = { task: (filters || {}).task || "" };
	const read = () => ({ ...readFilters((name) => dialog.get_value(name)), ...fixed });
	const changed = () => {
		if (grid) grid.store.filters = read();
	};
	const [postal, near, territory, model, skill, dealer, pricing, hours, areaOnly] = filterFields(changed);
	const dialog = new frappe.ui.Dialog({
		title,
		size: "extra-large",
		fields: [
			postal,
			near,
			territory,
			{ fieldtype: "Column Break" },
			model,
			skill,
			{ fieldtype: "Column Break" },
			dealer,
			pricing,
			hours,
			areaOnly,
			{ fieldtype: "Section Break" },
			{ fieldtype: "HTML", fieldname: "grid" },
		],
		primary_action_label: __("Book visit"),
		primary_action: () => {
			const row = grid && grid.picked();
			if (!row) {
				frappe.msgprint(__("Pick a contractor first, or use No contractor can take it."));
				return;
			}
			onPick(row, dialog);
		},
		secondary_action_label: __("No contractor can take it"),
		secondary_action: () => onNone(dialog),
	});
	dialog.$wrapper.addClass("ce-dialog");
	dialog.onhide = () => grid && grid.destroy();
	dialog.set_values(filters || {}).then(() => {
		dialog.show();
		frappe.xcall(`${API}.get_columns`).then((columns) => {
			const host = $("<div></div>").appendTo(dialog.fields_dict.grid.$wrapper).get(0);
			grid = mount(host, {
				columns: columns.filter((column) => DIALOG_COLUMNS.includes(column.fieldname)),
				filters: read(),
				pickable: true,
			});
		});
	});
	return dialog;
}

frappe.provide("hub_erp.contractor_explorer");
hub_erp.contractor_explorer.mount = mount;
hub_erp.contractor_explorer.pick = pick;
hub_erp.contractor_explorer.filterFields = filterFields;
hub_erp.contractor_explorer.readFilters = readFilters;
