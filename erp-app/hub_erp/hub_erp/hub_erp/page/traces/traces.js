// License: MIT
// The Traces page: the job runs and API calls of this site, read in the browser from the day files in the bucket and the
// ones not shipped yet (docs/erp-app/traces-reading.md). It is a framework UI kit app (frontend/src/pages/traces/, built into
// public/frontend/traces/ by `bench build`). Who may open it, and so call its API, is the page's role list: System Manager,
// and any role a company adds in Role Permission for Page and Report. A user without it gets the framework's own
// "not permitted" screen: from the page loader, or from the app when the role is taken away while the page is open.

const TRACES_PAGE = "traces";
const TRACES_API = "hub_erp.traces.api.";
const TRACES_BUNDLE = "/assets/hub_erp/frontend/traces/";

frappe.pages[TRACES_PAGE].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Traces"),
		single_column: true,
	});
	const host = document.createElement("div");
	page.main[0].append(host);

	return frappe.require([`${TRACES_BUNDLE}traces.css`, `${TRACES_BUNDLE}traces.js`]).then(() => {
		wrapper.traces = hub_erp.traces.mount(host, {
			// The app says a refusal in place, or hands it to `notPermitted`, so Desk opens no dialog for it.
			call: (method, args) => hub_erp.data.call(`${TRACES_API}${method}`, args, { silent: true }),
			notPermitted: () => {
				wrapper.traces?.destroy();
				wrapper.traces = null;
				frappe.show_not_permitted(TRACES_PAGE);
			},
			// The Error Log of one run or call: the framework keeps its request id in `trace_id`.
			openErrorLog: (traceId) => frappe.set_route("List", "Error Log", { trace_id: traceId }),
			site: frappe.boot.sitename,
			// The saved views are kept in the browser per site and user (frontend/src/pages/traces/lib/views.js).
			user: frappe.session.user,
			// DuckDB's and Perspective's files are in its duckdb/ and perspective/ (frontend/src/pages/traces/assets.mjs).
			assets: TRACES_BUNDLE,
			opfs: () => navigator.storage.getDirectory(),
		});
		wrapper.traces.show(frappe.get_route().slice(1));
	});
};

frappe.pages[TRACES_PAGE].on_page_show = function (wrapper) {
	wrapper.traces?.show(frappe.get_route().slice(1));
};
