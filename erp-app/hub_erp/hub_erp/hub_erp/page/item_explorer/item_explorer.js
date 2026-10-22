// License: MIT
// The Item Explorer page: Desk's own page head and filter controls, and under them the Vue grid
// (public/js/item_explorer.bundle.js), which loads rows from the server as the user scrolls. The grid is a part
// picker: the user ticks parts, and Make > Sales Order / Material Request / Purchase Order opens a new order with them.
// The filters other apps add come from `frappe.boot.hub_erp_item_explorer_filters` (hub_erp_item_explorer_filters hook).
// With a BOM and "Compare with", the grid shows what changed from the second BOM to the first.
// When the BOM has an Exploded View, the Drawing control opens the drawing beside the grid (public/js/item_explorer/drawing_pane.js):
// a click on a callout highlights its rows, and a tick on a row flies the drawing to its callout.

const API = "hub_erp.item_explorer.api";
const DRAWING_API = "hub_erp.exploded_view.api";
// The page's user settings (Desk keeps them per user, by this name).
const SETTINGS = "item-explorer";

frappe.pages["item-explorer"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Item Explorer"),
		single_column: true,
	});
	// `quiet`: the page is setting several controls at once and reads the grid's filters once, after.
	// `bomItem`: the item of the chosen BOM, for the Compare with list.
	// `ready`: resolves when the grid is up. `drawingBom`: the BOM the Drawing control lists views of; `drawingToken` drops the
	// answer of a list the user has moved on from; `wantedDrawing`: a view a link asked for, opened when the list arrives;
	// `pane`: the open Drawing pane, and `paneToken` drops the answer of a pane the user has closed.
	const state = (wrapper.item_explorer = {
		page,
		grid: null,
		quiet: false,
		bomItem: "",
		ready: null,
		drawingBom: "",
		drawingToken: 0,
		wantedDrawing: "",
		pane: null,
		paneToken: 0,
	});
	const extraFilters = frappe.boot.hub_erp_item_explorer_filters || [];
	const names = [
		"search",
		"item_group",
		"warehouse",
		"bom",
		"compare_with",
		"show_unchanged",
		"show_disabled",
		...extraFilters.map((field) => field.fieldname),
	];
	const read = () => {
		const filters = {};
		for (const name of names) {
			const value = page.fields_dict[name].get_value();
			filters[name] = typeof value === "boolean" ? Number(value) : value || "";
		}
		return filters;
	};
	// The grid starts after its columns arrive; the controls can change before that.
	const changed = () => {
		if (state.quiet) return;
		if (state.grid) state.grid.store.filters = read();
		sync_drawings(state);
	};
	state.changed = changed;
	state.read = read;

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
		change: () => bom_changed(wrapper),
	});
	page.add_field({
		fieldname: "compare_with",
		label: __("Compare with"),
		fieldtype: "Link",
		options: "BOM",
		// The other BOMs of the item of the chosen BOM, newest first.
		get_query: () => ({ query: `${API}.search_boms`, filters: state.bomItem ? { item: state.bomItem } : {} }),
		change: changed,
	});
	// The Drawing control is not a filter. It shows only when the chosen BOM has an Exploded View.
	page.add_field({
		fieldname: "drawing",
		label: __("Drawing"),
		fieldtype: "Select",
		options: "",
		change: () => drawing_chosen(wrapper),
	});
	$(page.fields_dict.drawing.wrapper).hide();
	page.add_field({ fieldname: "show_unchanged", label: __("Show unchanged"), fieldtype: "Check", change: changed });
	page.add_field({ fieldname: "show_disabled", label: __("Show disabled"), fieldtype: "Check", change: changed });
	for (const field of extraFilters) {
		page.add_field({ ...field, change: changed });
	}

	page.set_secondary_action(__("Refresh"), () => state.grid && state.grid.refresh(), "refresh");
	page.add_inner_button(__("Compare with previous version"), () => compare_with_previous(wrapper));
	for (const doctype of ["Sales Order", "Material Request", "Purchase Order"]) {
		page.add_inner_button(
			__(doctype),
			() => state.grid && hub_erp.item_explorer.make_order(doctype, state.grid.picked()),
			__("Make")
		);
	}
	page.add_menu_item(__("Rows per call"), () => ask_page_size(wrapper));

	// The labels of the BOM Item fields that a changed line names, such as Amount and Rate.
	frappe.model.with_doctype("BOM Item");

	// Vue empties the element it mounts on, so it gets its own, below Desk's filter row. The Drawing pane is beside it.
	const split = $('<div class="item-explorer-split hub-page"></div>').appendTo(page.main);
	const host = $('<div class="item-explorer"></div>').appendTo(split).get(0);
	state.drawingHost = $('<div class="item-explorer-drawing" hidden></div>').appendTo(split).get(0);
	// Desk loads a DocType's user settings with the DocType; a page's are read here.
	const settings = frappe.model.user_settings.get(SETTINGS);
	state.ready = Promise.all([frappe.xcall(`${API}.get_columns`), settings, frappe.require("item_explorer.bundle.js")]).then(([columns, saved]) => {
		frappe.model.user_settings[SETTINGS] = saved;
		state.grid = hub_erp.item_explorer.mount(host, {
			columns,
			filters: read(),
			pageSize: saved.page_size,
			extraFilters,
		});
	});
};

frappe.pages["item-explorer"].on_page_show = function (wrapper) {
	// A link to /app/item-explorer?bom=...&compare_with=... (or frappe.set_route with route options) fills the
	// controls. All of them are set before the grid reads them, so it asks the server once. `drawing` has no list to choose
	// from until the BOM is set, so it waits for the list (see `show_drawings`).
	const state = wrapper.item_explorer;
	const given = frappe.route_options || {};
	const options = Object.entries(given).filter(([name]) => name !== "drawing" && state.page.fields_dict[name]);
	state.wantedDrawing = given.drawing || "";
	frappe.route_options = null;
	if (!options.length) {
		if (state.wantedDrawing) sync_drawings(state, true);
		return;
	}
	state.quiet = true;
	Promise.all(options.map(([name, value]) => state.page.fields_dict[name].set_value(value)))
		.then(() => remember_bom_item(state))
		.finally(() => {
			state.quiet = false;
			state.changed();
			if (state.wantedDrawing) sync_drawings(state, true);
		});
};

// The views of the chosen BOM, for the Drawing control; and the pane of the one chosen. A new BOM has other drawings, so
// the pane closes. `again`: list them though the BOM is the same (a link asked for a view).
function sync_drawings(state, again = false) {
	const bom = state.page.fields_dict.bom.get_value() || "";
	if (bom === state.drawingBom && !again) return;
	state.drawingBom = bom;
	const token = ++state.drawingToken;
	close_drawing(state);
	if (!bom) return show_drawings(state, []);
	frappe.xcall(`${DRAWING_API}.drawings_for_bom`, { bom }).then(
		(found) => token === state.drawingToken && show_drawings(state, found.map((drawing) => drawing.view)),
		() => token === state.drawingToken && show_drawings(state, [])
	);
}

function show_drawings(state, views) {
	const field = state.page.fields_dict.drawing;
	field.df.options = ["", ...views].join("\n");
	field.refresh();
	field.set_input("");
	$(field.wrapper).toggle(views.length > 0);
	const wanted = state.wantedDrawing;
	state.wantedDrawing = "";
	if (wanted && views.includes(wanted)) field.set_value(wanted);
}

function drawing_chosen(wrapper) {
	const state = wrapper.item_explorer;
	const name = state.page.fields_dict.drawing.get_value();
	if (name) open_drawing(state, name);
	else close_drawing(state);
}

function close_drawing(state) {
	state.paneToken++;
	if (state.pane) state.pane.destroy();
	state.pane = null;
	state.drawingHost.hidden = true;
}

// Beside the grid: the drawing of the view, joined to the grid (see drawing_pane.js). The page's colours and the viewer's own
// style come with its bundle.
function open_drawing(state, name) {
	close_drawing(state);
	const token = state.paneToken;
	state.drawingHost.hidden = false;
	Promise.all([
		frappe.xcall(`${DRAWING_API}.get_view`, { name }),
		frappe.require(["exploded_view.bundle.js", "exploded_view.bundle.css"]),
		state.ready,
	]).then(
		([view]) => {
			if (token !== state.paneToken) return;
			state.pane = hub_erp.item_explorer.mountDrawing(state.drawingHost, {
				grid: state.grid,
				view,
				mountViewer: hub_erp.exploded_view.mount,
				partInfo: (item_codes) => frappe.xcall(`${DRAWING_API}.get_part_info`, { item_codes }),
				translate: __,
				locale: frappe.boot.lang,
			});
		},
		() => token === state.paneToken && close_drawing(state)
	);
}

// The item of the chosen BOM, for the Compare with list.
function remember_bom_item(state) {
	const bom = state.page.fields_dict.bom.get_value();
	if (!bom) {
		state.bomItem = "";
		return Promise.resolve();
	}
	return frappe.db.get_value("BOM", bom, "item").then((r) => (state.bomItem = (r.message || {}).item || ""));
}

// A BOM to compare with belongs to the BOM it was chosen beside, so a new BOM brings its own previous version.
function bom_changed(wrapper) {
	const state = wrapper.item_explorer;
	if (state.quiet) return;
	const bom = state.page.fields_dict.bom.get_value();
	const compare = state.page.fields_dict.compare_with;
	if (!bom || !compare.get_value()) {
		remember_bom_item(state).then(state.changed);
		return;
	}
	// The Compare with list (and its check of the value) holds only BOMs of the item, so it must be the new item first.
	Promise.all([frappe.xcall(`${API}.previous_bom`, { bom }), remember_bom_item(state)]).then(([previous]) =>
		set_compare_with(state, previous)
	);
}

function compare_with_previous(wrapper) {
	const state = wrapper.item_explorer;
	const bom = state.page.fields_dict.bom.get_value();
	if (!bom) {
		frappe.msgprint(__("Choose a BOM first."));
		return;
	}
	Promise.all([frappe.xcall(`${API}.previous_bom`, { bom }), remember_bom_item(state)]).then(([previous]) => {
		if (!previous) {
			frappe.msgprint(__("{0} is the first version of its item: there is no earlier BOM to compare it with.", [bom]));
		}
		set_compare_with(state, previous);
	});
}

// Sets the control, then reads the filters once more in case it already held that value and fired nothing.
function set_compare_with(state, previous) {
	state.page.fields_dict.compare_with.set_value(previous || "").then(state.changed);
}

// The page size is a user setting. The site's "Max rows per call" (Item Explorer Settings) is the most it can be.
function ask_page_size(wrapper) {
	const grid = wrapper.item_explorer.grid;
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
			const size = hub_erp.item_explorer.pageSizeFor(page_size, limit);
			grid.store.pageSize = size;
			frappe.model.user_settings.save(SETTINGS, "page_size", size);
		},
		__("Rows per call")
	);
}
