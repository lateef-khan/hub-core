// License: MIT
// The Parts Explorer's grid: a Vue app (TanStack Table, Virtual and Query) that the Desk page `parts-explorer` mounts.
// Vue is Frappe's own copy, found by the bundle build (see package.json).
import { createApp, reactive } from "vue";
import { QueryClient, VueQueryPlugin } from "@tanstack/vue-query";
import PartsExplorer from "./parts_explorer/PartsExplorer.vue";
import { toColumns } from "./parts_explorer/columns.js";
import { pageSizeFor } from "./parts_explorer/paging.js";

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
	});
	const queryClient = new QueryClient({
		defaultOptions: { queries: { gcTime: KEEP_MS, refetchOnWindowFocus: false, retry: false } },
	});
	const app = createApp(PartsExplorer, { store, columns: toColumns(options.columns) });
	app.use(VueQueryPlugin, { queryClient });
	app.mount(host);
	return {
		store,
		// Forget what is cached and read the first page again (the stock changed).
		refresh: () => {
			store.refreshes++;
			return queryClient.resetQueries({ queryKey: ["parts-explorer"] });
		},
		destroy: () => app.unmount(),
	};
}

frappe.provide("hub_erp.parts_explorer");
hub_erp.parts_explorer.mount = mount;
hub_erp.parts_explorer.pageSizeFor = pageSizeFor;
