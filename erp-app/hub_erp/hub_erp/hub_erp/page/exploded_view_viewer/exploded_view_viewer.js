// License: MIT
// The Exploded View viewer page: /app/exploded-view-viewer/<Exploded View>, and ?callout=<number> to fly to a callout. The
// viewer itself is the bundle exploded_view.bundle.js (public/js/exploded_view/); this page loads the record, gives the
// viewer the price and stock calls, and lets the user pick another view.

const API = "hub_erp.exploded_view.api";

frappe.pages["exploded-view-viewer"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Exploded View"),
		single_column: true,
	});
	// `name`: the view on the page; `token` drops the answer of a load the user has moved on from.
	const state = (wrapper.exploded_view = { page, viewer: null, name: "", token: 0 });
	state.host = $('<div class="ev-host hub-page"></div>').appendTo(page.main).get(0);

	page.add_field({
		fieldname: "view",
		label: __("Exploded View"),
		fieldtype: "Link",
		options: "Exploded View",
		change: () => {
			const name = page.fields_dict.view.get_value();
			if (name && name !== state.name) frappe.set_route("exploded-view-viewer", name);
		},
	});
	page.set_secondary_action(__("Open the record"), () => state.name && frappe.set_route("Form", "Exploded View", state.name));
	state.bundle = frappe.require(["exploded_view.bundle.js", "exploded_view.bundle.css"]);
};

frappe.pages["exploded-view-viewer"].on_page_show = function (wrapper) {
	const state = wrapper.exploded_view;
	const [, name] = frappe.get_route();
	const callout = frappe.route_options?.callout;
	frappe.route_options = null;
	if (!name) return;
	if (name === state.name && state.viewer) {
		if (callout) state.viewer.select(callout);
		return;
	}
	open_view(state, name, callout);
};

function open_view(state, name, callout) {
	const token = ++state.token;
	state.name = name;
	state.page.fields_dict.view.set_value(name);
	state.page.set_title(name);
	if (state.viewer) {
		state.viewer.destroy();
		state.viewer = null;
	}
	Promise.all([hub_erp.data.read("Exploded View", `${API}.get_view`, { name }), state.bundle]).then(
		([view]) => {
			if (token !== state.token) return;
			state.page.set_title(view.title || name);
			state.viewer = hub_erp.exploded_view.mount(state.host, {
				view,
				callout,
				partInfo: (item_codes) => hub_erp.data.read("Item", `${API}.get_part_info`, { item_codes }),
				translate: __,
				locale: frappe.boot.lang,
			});
			state.viewer.whenReady.catch(() => {});
		},
		() => {
			if (token === state.token) state.name = "";
		}
	);
}
