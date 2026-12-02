// License: MIT
// The Customer form (hooks.py `doctype_js`, after service_coverage.js, form_section.js and register_serial.js): the Customer 360 summary at the top of the form, above the tabs,
// so it shows on every tab. It is placed by `hub_erp.service.place_section`, so Desk's own CSS spaces its sides and its foot like
// the fields below. It is a framework UI kit app (frontend/src/pages/customer_360/, built into public/frontend/customer_360/ by `bench build`)
// that reads the customer with `hub_erp.service.customer_360.get`. The form below it is the framework's own.

const API = "hub_erp.service.customer_360";
const BUNDLE = "/assets/hub_erp/frontend/customer_360/";
const HOLDER = "hub-customer-summary-holder";

frappe.ui.form.on("Customer", {
	refresh(frm) {
		return show_summary(frm);
	},
});

// Each refresh takes a draw number; a summary is drawn only for the latest one, since the app's script may load after the form has
// refreshed again or turned to another customer. The summary of an earlier draw is taken down first.
function show_summary(frm) {
	const draw = (frm.hub_summary_draw || 0) + 1;
	frm.hub_summary_draw = draw;
	drop_summary(frm);
	if (frm.is_new()) return Promise.resolve();
	const customer = frm.doc.name;
	return frappe.require([`${BUNDLE}customer_360.css`, `${BUNDLE}customer_360.js`]).then(() => {
		if (frm.hub_summary_draw !== draw) return;
		hub_erp.service.place_section(frm, HOLDER, "", '<div class="hub-customer-summary"></div>', { above_tabs: true });
		const host = frm.wrapper.querySelector(`.${HOLDER} .hub-customer-summary`);
		frm.hub_summary = {
			host,
			app: hub_erp.customer_360.mount(host, customer, {
				call: (method, args) => hub_erp.data.read("Customer", `${API}.${method}`, args),
				// A step asks any whitelisted method for a draft, and the draft opens in its form. The summary saves nothing.
				xcall: (method, args) => hub_erp.data.call(method, args),
				openDraft: (doc) => {
					frappe.model.sync(doc);
					frappe.set_route("Form", doc.doctype, doc.name);
				},
				// A case on one unit names it too, so the Issue opens with both.
				newCase: (name, serial_no) => frappe.new_doc("Issue", serial_no ? { customer: name, serial_no } : { customer: name }),
				// The Register dialog (register_serial.js) for the customer, with no case; `onDone` runs after it saved.
				registerSerial: (name, onDone) => hub_erp.service.register_serial({ customer: name, onDone }),
				formLink: (doctype, name) => frappe.utils.get_form_link(doctype, name),
				formatDate: (iso) => frappe.datetime.str_to_user(iso),
				get today() {
					return frappe.datetime.get_today();
				},
				user: frappe.session.user,
			}),
		};
	});
}

function drop_summary(frm) {
	frm.hub_summary?.app.destroy();
	frm.layout.wrapper.find(`.${HOLDER}`).remove();
	frm.hub_summary = null;
}
