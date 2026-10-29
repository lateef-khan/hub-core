// License: MIT
// The Customer form (hooks.py `doctype_js`): the "Customer at a glance" strip, from customer_glance.js, and View > Customer 360,
// the page for this customer (page/customer_360/).
frappe.ui.form.on("Customer", {
	refresh(frm) {
		hub_erp.service.show_glance(frm, frm.doc.name, {});
		if (!frm.is_new()) frm.add_custom_button(__("Customer 360"), () => frappe.set_route("customer-360", frm.doc.name), __("View"));
	},
});
