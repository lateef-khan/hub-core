// License: MIT
// The Item Explorer's grid: a Vue app (TanStack Table, Virtual and Query) that the Desk page `item-explorer` mounts.
// Vue is Frappe's own copy, found by the bundle build (see package.json).
import { createApp, reactive, watch } from "vue";
import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import "./explorer_grid/grid.css";
import ItemExplorer from "./item_explorer/ItemExplorer.vue";
import { toColumns } from "./item_explorer/columns.js";
import { make_order } from "./item_explorer/add_to_table.js";
import { pageSizeFor } from "./explorer_grid/paging.js";
import { mountDrawingPane } from "./item_explorer/drawing_pane.js";
import { drawingControl, showDrawingHint, viewToOpen } from "./item_explorer/drawing_button.js";

// Rows and rows-under-a-row are kept for this long after the grid stops showing them, so going back to a filter or
// a sort seen before costs no call.
const KEEP_MS = 30 * 60 * 1000;

// `host` is an element the page made for the grid: Vue empties what it mounts on, and Desk's filter row is in the
// page's own main element. `options`: `columns` (the server's), `filters`, `pageSize`.
function mount(host, options) {
	// The page's filter controls write `store.filters`; the grid reads it.
	const store = reactive({
		filters: options.filters || {},
		pageSize: pageSizeFor(options.pageSize),
		// The text typed under the column headings, `{column: text}`; the grid writes it, and sends it with `filters`.
		columnFilters: {},
		maxPageLength: 0,
		refreshes: 0,
		// The parts the user ticked, by item code (see picks.js), and whether the user hid the Picked tray.
		picks: new Map(),
		trayHidden: false,
		// The Drawing pane (drawing_link.js): the rows it asks the grid to highlight, whether the grid found one, and what the
		// grid calls with the rows the user ticked.
		focus: null,
		focusFound: null,
		onPick: null,
		// What the grid calls when the user clicks the drawing icon of a row (the row): the page chooses the row's BOM and opens
		// its drawing.
		onOpenDrawing: null,
	});
	const queryClient = new QueryClient({
		defaultOptions: { queries: { gcTime: KEEP_MS, refetchOnWindowFocus: false, retry: false } },
	});
	const app = createApp(ItemExplorer, { store, columns: toColumns(options.columns) });
	app.use(VueQueryPlugin, { queryClient });
	app.mount(host);
	return {
		store,
		// The picked parts, in the order they were picked: `{item_code, item_name, qty, stock_uom, source}`.
		picked: () => [...store.picks.values()].map((pick) => ({ ...pick })),
		// Calls `callback` when what `getter(store)` returns changes. Returns the function that stops it.
		watch: (getter, callback) => watch(() => getter(store), callback),
		// Forget what is cached and read the first page again (the stock changed).
		refresh: () => {
			store.refreshes++;
			return queryClient.resetQueries({ queryKey: ["item-explorer"] });
		},
		destroy: () => app.unmount(),
	};
}

frappe.provide("hub_erp.item_explorer");
hub_erp.item_explorer.mount = mount;
hub_erp.item_explorer.pageSizeFor = pageSizeFor;
hub_erp.item_explorer.mountDrawing = mountDrawingPane;
hub_erp.item_explorer.drawingControl = drawingControl;
hub_erp.item_explorer.showDrawingHint = showDrawingHint;
hub_erp.item_explorer.viewToOpen = viewToOpen;
hub_erp.item_explorer.make_order = make_order;
