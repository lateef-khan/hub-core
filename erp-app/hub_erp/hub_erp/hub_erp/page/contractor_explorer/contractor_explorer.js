// License: MIT
// The Contractor Explorer page: Desk's own page head and filter controls, and under them the Vue grid
// (public/js/contractor_explorer.bundle.js). It lists the contractors ranked for a visit: those who serve its area
// (postal code, territory) first, then those with the skills it needs, then by the estimate of a visit; with a Customer, its
// preferred contractors come first, and an assignment rule's steps can rank it instead. Book visit on a
// visit opens the same grid in a dialog to pick one.

const API = "hub_erp.service.contractors.api";

frappe.pages["contractor-explorer"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Contractor Explorer"),
		single_column: true,
	});
	const state = (wrapper.contractor_explorer = { page, grid: null, quiet: false });
	const read = () => hub_erp.contractor_explorer.readFilters((name) => page.fields_dict[name].get_value());
	const changed = () => {
		if (!state.quiet && state.grid) state.grid.store.filters = read();
	};
	state.changed = changed;

	page.set_secondary_action(__("Refresh"), () => state.grid?.refresh(), "refresh");

	// Vue empties the element it mounts on, so it gets its own, below Desk's filter row.
	const host = $('<div class="contractor-explorer hub-page"></div>').appendTo(page.main).get(0);
	state.ready = frappe.require("contractor_explorer.bundle.js").then(() => {
		for (const field of hub_erp.contractor_explorer.filterFields(changed)) page.add_field(field);
		return hub_erp.data.read("Supplier", `${API}.get_columns`).then((columns) => {
			state.grid = hub_erp.contractor_explorer.mount(host, { columns, filters: read(), refreshButton: page.btn_secondary.get(0) });
		});
	});
};

frappe.pages["contractor-explorer"].on_page_show = function (wrapper) {
	// A link to /app/contractor-explorer?postal_code=...&item_code=... (or route options) fills the controls, all of them
	// before the grid reads them, so it asks the server once.
	const state = wrapper.contractor_explorer;
	const given = frappe.route_options || {};
	frappe.route_options = null;
	state.ready.then(() => {
		const options = Object.entries(given).filter(([name]) => state.page.fields_dict[name]);
		if (!options.length) return;
		state.quiet = true;
		Promise.all(options.map(([name, value]) => state.page.fields_dict[name].set_value(value))).finally(() => {
			state.quiet = false;
			state.changed();
		});
	});
};
