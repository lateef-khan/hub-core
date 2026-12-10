// License: MIT

const DEFAULT_ITEM_FILTERS = [["Item", "disabled", "=", 0]];

const API = "hub_erp.item_explorer.api";
const DRAWING_API = "hub_erp.exploded_view.api";
const SETTINGS = "item-explorer";

frappe.pages["item-explorer"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Item Explorer"),
		single_column: true,
	});
	const state = (wrapper.item_explorer = {
		page,
		grid: null,
		quiet: false,
		bomItem: "",
		ready: null,
		filled: null,
		drawingBom: "",
		drawings: [],
		drawingToken: 0,
		wantedDrawing: "",
		wantFirst: false,
		pane: null,
		openView: "",
		paneToken: 0,
		drawingControl: [],
		drawingSeen: false,
	});
	const names = ["item_group", "warehouse", "bom", "compare_with"];
	const read = () => {
		const filters = {};
		for (const name of names) {
			const value = page.fields_dict[name].get_value();
			filters[name] = typeof value === "boolean" ? Number(value) : value || "";
		}
		filters.item_filters = state.itemFilters;
		return filters;
	};
	const changed = () => {
		if (state.quiet) return;
		if (state.grid) state.grid.store.filters = read();
		sync_drawings(state);
	};
	state.changed = changed;
	state.read = read;

	page.page_form.removeClass("row").addClass("flex");
	const boxes = $('<div class="standard-filter-section flex"></div>').appendTo(page.page_form);
	const filter_section = $('<div class="filter-section flex"></div>').appendTo(page.page_form);

	page.add_field({ fieldname: "item_group", label: __("Item Group"), fieldtype: "Link", options: "Item Group", change: changed }, boxes);
	page.add_field({ fieldname: "warehouse", label: __("Warehouse"), fieldtype: "Link", options: "Warehouse", change: changed }, boxes);
	page.add_field(hub_erp.item_explorer.bomField(() => bom_changed(wrapper)), boxes);
	page.add_field(
		{
			fieldname: "compare_with",
			label: __("Compare with"),
			fieldtype: "Link",
			options: "BOM",
			get_query: () => ({ query: `${API}.search_boms`, filters: state.bomItem ? { item: state.bomItem } : {} }),
			change: changed,
		},
		boxes
	);

	state.itemFilters = DEFAULT_ITEM_FILTERS;
	const filter_selector = $(`
		<div class="filter-selector">
			<div class="btn-group">
				<button class="btn btn-default btn-sm filter-button">
					<span class="filter-icon button-icon">${frappe.utils.icon("funnel")}</span>
					<span class="button-label hidden-xs">${__("Filter")}</span>
				</button>
				<button class="btn btn-default btn-sm filter-x-button" title="${__("Clear all filters")}">
					<span class="filter-icon button-icon">${frappe.utils.icon("x")}</span>
				</button>
			</div>
		</div>`).appendTo(filter_section);
	const filters_changed = () => {
		state.itemFilters = state.filterGroup.get_filters().map((filter) => filter.slice(0, 4));
		changed();
	};
	const item_meta = frappe.model.with_doctype("Item", () => {
		state.filterGroup = new frappe.ui.FilterGroup({
			doctype: "Item",
			filter_button: filter_selector.find(".filter-button"),
			filter_x_button: filter_selector.find(".filter-x-button"),
			on_change: filters_changed,
		});
		filter_selector.find(".filter-x-button").on("click", filters_changed);
		state.filterGroup.add_filters_to_filter_group(DEFAULT_ITEM_FILTERS);
		state.filterGroup.update_filter_button();
	});

	page.set_secondary_action(__("Refresh"), () => state.grid?.refresh(), "refresh");
	page.add_inner_button(__("Compare with previous version"), () => compare_with_previous(wrapper));
	page.add_menu_item(__("Rows per call"), () => ask_page_size(wrapper));

	frappe.model.with_doctype("BOM Item");

	const split = $('<div class="item-explorer-split hub-page"></div>').appendTo(page.main);
	const host = $('<div class="item-explorer"></div>').appendTo(split).get(0);
	state.drawingHost = $('<div class="item-explorer-drawing" hidden></div>').appendTo(split).get(0);
	const settings = frappe.model.user_settings.get(SETTINGS);
	state.ready = Promise.all([
		hub_erp.data.read("Item", `${API}.get_columns`),
		settings,
		frappe.require("item_explorer.bundle.js"),
		item_meta,
	]).then(([columns, saved]) => {
		const start = () => {
			frappe.model.user_settings[SETTINGS] = saved;
			state.drawingSeen = !!saved.drawing_seen;
			state.grid = hub_erp.item_explorer.mount(host, {
				columns,
				filters: read(),
				pageSize: saved.page_size,
				make: true,
				refreshButton: page.btn_secondary.get(0),
			});
			state.grid.store.onOpenDrawing = (row) => open_drawing_of_row(state, row);
			for (const name of ["bom", "compare_with"]) hub_erp.item_explorer.showBomChoices(page.fields_dict[name]);
		};
		return Promise.resolve(state.filled).then(start, start);
	});
};

frappe.pages["item-explorer"].on_page_show = function (wrapper) {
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
	state.filled = Promise.all(options.map(([name, value]) => state.page.fields_dict[name].set_value(value)))
		.then(() => remember_bom_item(state))
		.finally(() => {
			state.quiet = false;
			state.changed();
			if (state.wantedDrawing) sync_drawings(state, true);
		});
};

function sync_drawings(state, again = false) {
	const bom = state.page.fields_dict.bom.get_value() || "";
	if (bom === state.drawingBom && !again) return;
	state.drawingBom = bom;
	const token = ++state.drawingToken;
	state.drawings = [];
	close_drawing(state);
	if (!bom) return show_drawings(state, []);
	hub_erp.data.read("Exploded View", `${DRAWING_API}.drawings_for_bom`, { bom }).then(
		(found) => token === state.drawingToken && show_drawings(state, found),
		() => token === state.drawingToken && show_drawings(state, [])
	);
}

function show_drawings(state, views) {
	state.drawings = views;
	const wanted = state.wantedDrawing;
	const first = state.wantFirst;
	state.wantedDrawing = "";
	state.wantFirst = false;
	const view = wanted || first ? hub_erp_item_explorer().viewToOpen(views, wanted) : "";
	if (view) open_drawing(state, view);
	else render_drawing_control(state);
}

function open_drawing_of_row(state, row) {
	const field = state.page.fields_dict.bom;
	if (!row.bom) return;
	if ((field.get_value() || "") === row.bom && state.drawingBom === row.bom) {
		const view = state.openView || hub_erp_item_explorer().viewToOpen(state.drawings);
		if (view && view !== state.openView) open_drawing(state, view);
		return;
	}
	state.wantFirst = true;
	field.set_value(row.bom);
}

const hub_erp_item_explorer = () => hub_erp.item_explorer;

function render_drawing_control(state) {
	state.ready.then(() => {
		const { inner_toolbar } = state.page;
		for (const remove of state.drawingControl) remove();
		state.drawingControl = [];
		const explorer = hub_erp_item_explorer();
		const control = explorer.drawingControl(state.drawings, state.openView);
		if (!control) return;
		const label = __("Drawing");
		if (control.kind === "button") add_drawing_button(state, control, label);
		else add_drawing_group(state, control, label);

		if (explorer.showDrawingHint({ hasDrawing: true, open: state.openView, seen: state.drawingSeen })) {
			const hint = $(`<span class="indicator-pill blue item-explorer-drawing-hint"></span>`)
				.text(__("This BOM has a drawing"))
				.appendTo(inner_toolbar);
			state.drawingControl.push(() => hint.remove());
		}
	});
}

function add_drawing_button(state, control, label) {
	const toggle = (view) => (state.openView === view ? close_drawing(state) : open_drawing(state, view));
	const button = state.page.add_inner_button(label, () => toggle(state.drawings[0].view));
	if (button?.toggleClass) button.toggleClass("btn-primary", control.active).attr("aria-pressed", control.active);
	state.drawingControl.push(() => state.page.remove_inner_button(label));
}

function add_drawing_group(state, control, label) {
	for (const item of control.items) {
		const entry = state.page.add_inner_button(item.title, () => open_drawing(state, item.view), label);
		if (entry?.toggleClass) entry.toggleClass("active", item.active).attr("aria-current", item.active ? "true" : null);
		state.drawingControl.push(() => state.page.remove_inner_button(item.title, label));
	}

	if (control.hide) {
		const hide = __("Hide drawing");
		state.page.add_inner_button(hide, () => close_drawing(state), label);
		state.drawingControl.push(() => state.page.remove_inner_button(hide, label));
	}

	state.drawingControl.push(() => state.page.remove_inner_button(label));
}

function close_drawing(state) {
	state.paneToken++;
	if (state.pane) state.pane.destroy();
	state.pane = null;
	state.openView = "";
	state.drawingHost.hidden = true;
	render_drawing_control(state);
}

function open_drawing(state, name) {
	close_drawing(state);
	const token = state.paneToken;
	state.openView = name;
	state.drawingHost.hidden = false;
	if (!state.drawingSeen) {
		state.drawingSeen = true;
		frappe.model.user_settings.save(SETTINGS, "drawing_seen", 1);
	}
	render_drawing_control(state);
	Promise.all([
		hub_erp.data.read("Exploded View", `${DRAWING_API}.get_view`, { name }),
		frappe.require(["exploded_view.bundle.js", "exploded_view.bundle.css"]),
		state.ready,
	]).then(
		([view]) => {
			if (token !== state.paneToken) return;
			state.pane = hub_erp.item_explorer.mountDrawing(state.drawingHost, {
				grid: state.grid,
				view,
				onClose: () => close_drawing(state),
				mountViewer: hub_erp.exploded_view.mount,
				partInfo: (item_codes) => hub_erp.data.read("Item", `${DRAWING_API}.get_part_info`, { item_codes }),
				translate: __,
				locale: frappe.boot.lang,
				openButton: frappe.boot.hub_erp_item_explorer?.open_item !== false,
			});
		},
		() => token === state.paneToken && close_drawing(state)
	);
}

function remember_bom_item(state) {
	const bom = state.page.fields_dict.bom.get_value();
	if (!bom) {
		state.bomItem = "";
		return Promise.resolve();
	}
	return hub_erp.data
		.read("BOM", "frappe.client.get_value", { doctype: "BOM", filters: bom, fieldname: "item" }, { type: "GET" })
		.then((found) => (state.bomItem = found?.item || ""));
}

function bom_changed(wrapper) {
	const state = wrapper.item_explorer;
	if (state.quiet) return;
	const bom = state.page.fields_dict.bom.get_value();
	const compare = state.page.fields_dict.compare_with;
	if (!bom || !compare.get_value()) {
		remember_bom_item(state).then(state.changed);
		return;
	}
	Promise.all([hub_erp.data.read("BOM", `${API}.previous_bom`, { bom }), remember_bom_item(state)]).then(([previous]) =>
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
	Promise.all([hub_erp.data.read("BOM", `${API}.previous_bom`, { bom }), remember_bom_item(state)]).then(([previous]) => {
		if (!previous) {
			frappe.msgprint(__("{0} is the first version of its item: there is no earlier BOM to compare it with.", [bom]));
		}
		set_compare_with(state, previous);
	});
}

function set_compare_with(state, previous) {
	state.page.fields_dict.compare_with.set_value(previous || "").then(state.changed);
}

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
