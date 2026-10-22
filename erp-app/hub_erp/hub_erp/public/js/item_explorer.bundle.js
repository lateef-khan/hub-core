// License: MIT
// The Item Explorer's grid: a Vue app (TanStack Table, Virtual and Query) that the Desk page `item-explorer` mounts.
// Vue is Frappe's own copy, found by the bundle build (see package.json).
import { createApp, reactive } from "vue";
import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import ItemExplorer from "./item_explorer/ItemExplorer.vue";
import { toColumns } from "./item_explorer/columns.js";
import { make_order } from "./item_explorer/add_to_table.js";
import { pageSizeFor } from "./item_explorer/paging.js";

// Rows and rows-under-a-row are kept for this long after the grid stops showing them, so going back to a filter or
// a sort seen before costs no call.
const KEEP_MS = 30 * 60 * 1000;

// `host` is an element the page made for the grid: Vue empties what it mounts on, and Desk's filter row is in the
// page's own main element. `options`: `columns` (the server's), `filters`, `pageSize`, `extraFilters`.
function mount(host, options) {
	// The page's filter controls write `store.filters`; the grid reads it.
	const store = reactive({
		filters: options.filters || {},
		pageSize: pageSizeFor(options.pageSize),
		extraFilters: options.extraFilters || [],
		maxPageLength: 0,
		refreshes: 0,
		// The parts the user ticked, by item code (see picks.js), and whether the user hid the Picked tray.
		picks: new Map(),
		trayHidden: false,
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
hub_erp.item_explorer.make_order = make_order;
