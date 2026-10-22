// License: MIT
// "My visits": the technician's page for a phone. Desk's own page frame and head, and under them a Vue app built with
// frappe-ui (frontend/, built into public/frontend/my_visits/ by `bench build`). The route after the page name picks the
// screen: `/desk/my-visits` is today's list, `/desk/my-visits/<task>` is one visit. The app calls
// hub_erp.service.phone_visit with the signed-in user's own rights.

const API = "hub_erp.service.phone_visit";
const BUNDLE = "/assets/hub_erp/frontend/my_visits/";

frappe.pages["my-visits"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("My visits"), single_column: true });
	// The app mounts on its own element: Vue empties what it mounts on, and Desk's page head is in the page's main element.
	const host = document.createElement("div");
	page.main.append(host);
	const state = (wrapper.my_visits = { page, app: null, ready: null });
	state.ready = frappe.require([`${BUNDLE}my_visits.css`, `${BUNDLE}my_visits.js`]).then(() => {
		state.app = hub_erp.my_visits.mount(host, {
			call: (method, args) => frappe.xcall(`${API}.${method}`, args),
			// A visit's route, or the list's with no task. Desk keeps the browser's back button working.
			open: (task) => frappe.set_route(...(task ? ["my-visits", task] : ["my-visits"])),
			user: frappe.session.user,
		});
	});
};

frappe.pages["my-visits"].on_page_show = function (wrapper) {
	const state = wrapper.my_visits;
	state.ready.then(() => {
		state.app.show(frappe.get_route().slice(1));
		// Desk keeps the scroll of the page it came from: a new screen starts at the top.
		wrapper.querySelector(".main-section")?.scrollTo(0, 0);
	});
};
