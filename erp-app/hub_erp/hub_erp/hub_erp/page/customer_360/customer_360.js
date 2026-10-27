// License: MIT
// The Customer 360 page: /desk/customer-360/<Customer> (or ?customer=<Customer>). Desk's own page frame and head, and under
// them a Vue app built with frappe-ui (frontend/, built into public/frontend/customer_360/ by `bench build`): one search box, the
// customer's header with Call, Email and Open chat, and three cards: Right now, Machines (each with its next step) and
// History. This script gives the app the calls (hub_erp.service.customer_360) and the way to open a draft.

const API = "hub_erp.service.customer_360";
const BUNDLE = "/assets/hub_erp/frontend/customer_360/";

frappe.pages["customer-360"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Customer 360"), single_column: true });
	// The app mounts on its own element: Vue empties what it mounts on, and Desk's page head is in the page's main element.
	const host = document.createElement("div");
	page.main.append(host);
	// `shows` counts the times the page was shown; `customer` is the one on the page.
	const state = (wrapper.customer_360 = { page, app: null, ready: null, shows: 0, customer: "" });
	page.set_secondary_action(__("Open the customer"), () => {
		if (state.customer) frappe.set_route("Form", "Customer", state.customer);
	});
	state.ready = frappe.require([`${BUNDLE}customer_360.css`, `${BUNDLE}customer_360.js`]).then(() => {
		state.app = hub_erp.customer_360.mount(host, {
			call: (method, args) => frappe.xcall(`${API}.${method}`, args),
			// A step asks any whitelisted method for a draft, and the draft opens in its form. The page saves nothing.
			xcall: frappe.xcall,
			openDraft: (doc) => {
				frappe.model.sync(doc);
				frappe.set_route("Form", doc.doctype, doc.name);
			},
			open: (customer) => frappe.set_route("customer-360", customer),
			// A case on one unit names it too, so the Issue opens with both.
			newCase: (customer, serial_no) => frappe.new_doc("Issue", serial_no ? { customer, serial_no } : { customer }),
			formLink: (doctype, name) => frappe.utils.get_form_link(doctype, name),
			formatDate: (iso) => frappe.datetime.str_to_user(iso),
			get today() {
				return frappe.datetime.get_today();
			},
			user: frappe.session.user,
		});
	});
};

frappe.pages["customer-360"].on_page_show = function (wrapper) {
	const state = wrapper.customer_360;
	const [, name] = frappe.get_route();
	const customer = name || (frappe.route_options || {}).customer || "";
	frappe.route_options = null;
	state.customer = customer;
	state.page.set_title(customer ? `${__("Customer 360")}: ${customer}` : __("Customer 360"));
	// The app reads the customer again each time the page is shown, since a draft may have been made and work may have moved. It
	// makes a screen again when its route changes, so the count is part of the route.
	const shows = ++state.shows;
	state.ready.then(() => state.app.show(customer ? [customer, shows] : []));
};
