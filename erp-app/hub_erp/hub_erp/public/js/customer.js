// License: MIT
// The Customer form (hooks.py `doctype_js`): the "Customer at a glance" strip, from customer_glance.js.
frappe.ui.form.on("Customer", {
	refresh(frm) {
		hub_erp.service.show_glance(frm, frm.doc.name, {});
	},
});
