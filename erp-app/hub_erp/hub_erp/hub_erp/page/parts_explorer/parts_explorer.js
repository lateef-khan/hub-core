// License: MIT
// The Parts Explorer page: Desk's own page head and filter controls, and under them the Vue grid
// (public/js/parts_explorer.bundle.js), which loads rows from the server as the user scrolls.
// The filters other apps add come from `frappe.boot.hub_erp_parts_filters` (hub_erp_parts_filters hook).

const API = "hub_erp.parts_explorer.api";
// The page's user settings (Desk keeps them per user, by this name).
const SETTINGS = "parts-explorer";

frappe.pages["parts-explorer"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Parts Explorer"),
		single_column: true,
	});
	wrapper.parts_explorer = { page, grid: null };

	const extraFilters = frappe.boot.hub_erp_parts_filters || [];
	const names = ["search", "item_group", "warehouse", "bom", "show_disabled", ...extraFilters.map((field) => field.fieldname)];
	const read = () => {
		const filters = {};
		for (const name of names) {
			const value = page.fields_dict[name].get_value();
			filters[name] = typeof value === "boolean" ? Number(value) : value || "";
		}
		return filters;
	};
	// The grid starts after its columns arrive; the controls can change before that.
	const changed = () => wrapper.parts_explorer.grid && (wrapper.parts_explorer.grid.store.filters = read());

	page.add_field({ fieldname: "search", label: __("Search"), fieldtype: "Data", change: changed });
	page.add_field({ fieldname: "item_group", label: __("Item Group"), fieldtype: "Link", options: "Item Group", change: changed });
	page.add_field({ fieldname: "warehouse", label: __("Warehouse"), fieldtype: "Link", options: "Warehouse", change: changed });
	page.add_field({
		fieldname: "bom",
		label: __("BOM"),
		fieldtype: "Link",
		options: "BOM",
		// Item code, item name, BOM number or the day it was made; shows Version, Created and State.
		get_query: () => ({ query: `${API}.search_boms` }),
		change: changed,
	});
	page.add_field({ fieldname: "show_disabled", label: __("Show disabled"), fieldtype: "Check", change: changed });
	for (const field of extraFilters) {
		page.add_field({ ...field, change: changed });
	}

	page.set_secondary_action(__("Refresh"), () => wrapper.parts_explorer.grid && wrapper.parts_explorer.grid.refresh(), "refresh");
	page.add_menu_item(__("Rows per call"), () => ask_page_size(wrapper));

	// Vue empties the element it mounts on, so it gets its own, below Desk's filter row.
	const host = $('<div class="parts-explorer"></div>').appendTo(page.main).get(0);
	// Desk loads a DocType's user settings with the DocType; a page's are read here.
	const settings = frappe.model.user_settings.get(SETTINGS);
	Promise.all([frappe.xcall(`${API}.get_columns`), settings, frappe.require("parts_explorer.bundle.js")]).then(([columns, saved]) => {
		frappe.model.user_settings[SETTINGS] = saved;
		wrapper.parts_explorer.grid = hub_erp.parts_explorer.mount(host, {
			columns,
			filters: read(),
			pageSize: saved.page_size,
			extraFilters,
		});
	});
};

frappe.pages["parts-explorer"].on_page_show = function (wrapper) {
	// A link to /app/parts-explorer?bom=... (or frappe.set_route with route options) fills the controls.
	const { page } = wrapper.parts_explorer;
	for (const [name, value] of Object.entries(frappe.route_options || {})) {
		if (page.fields_dict[name]) page.fields_dict[name].set_value(value);
	}
	frappe.route_options = null;
};

// The page size is a user setting. The site's "Max rows per call" (Parts Explorer Settings) is the most it can be.
function ask_page_size(wrapper) {
	const grid = wrapper.parts_explorer.grid;
	if (!grid) return;
	const limit = grid.store.maxPageLength;
	frappe.prompt(
		{
			fieldname: "page_size",
			label: __("Rows per call"),
			fieldtype: "Int",
			reqd: 1,
			default: grid.store.pageSize,
			description: limit ? __("From 1 to {0}, the most this site sends in one call.", [limit]) : "",
		},
		({ page_size }) => {
			const size = hub_erp.parts_explorer.pageSizeFor(page_size, limit);
			grid.store.pageSize = size;
			frappe.model.user_settings.save(SETTINGS, "page_size", size);
		},
		__("Rows per call")
	);
}
