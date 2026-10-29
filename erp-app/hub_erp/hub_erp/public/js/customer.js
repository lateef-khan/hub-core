// License: MIT
// The Customer form (hooks.py `doctype_js`): the "Customer at a glance" strip, from customer_glance.js, View > Customer 360,
// the page for this customer (page/customer_360/), and the "Preferred Contractors" section, which shows only for a Customer
// of the dealer group of Support Settings, or of a group under it.
frappe.provide("hub_erp.service");

hub_erp.service.show_preferred_contractors = function (frm) {
	const group = frm.doc.customer_group || "";
	frm.toggle_display("preferred_contractors_section", false);
	if (!group) return;
	frappe.xcall("hub_erp.service.dealers.api.is_dealer_group", { group }).then((yes) => {
		if (yes && frm.doc.customer_group === group) frm.toggle_display("preferred_contractors_section", true);
	});
};

frappe.ui.form.on("Customer", {
	refresh(frm) {
		hub_erp.service.show_glance(frm, frm.doc.name, {});
		hub_erp.service.show_preferred_contractors(frm);
		if (!frm.is_new()) frm.add_custom_button(__("Customer 360"), () => frappe.set_route("customer-360", frm.doc.name), __("View"));
	},
	customer_group: (frm) => hub_erp.service.show_preferred_contractors(frm),
});
