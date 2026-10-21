// License: MIT
// The "Installed Base" button of a saved Customer (hooks.py `doctype_js`): the Installed Base report for this customer.
frappe.ui.form.on("Customer", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(
			__("Installed Base"),
			() => frappe.set_route("query-report", "Installed Base", { customer: frm.doc.name }),
			__("View")
		);
	},
});
