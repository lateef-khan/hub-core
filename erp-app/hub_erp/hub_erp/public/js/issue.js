// License: MIT
// The Issue form (hooks.py `doctype_js`): what the coverage of its unit says, and "Warranty Claim" under Create, like
// ERPNext's own "Task" button.
frappe.ui.form.on("Issue", {
	refresh(frm) {
		hub_erp.service.show_coverage(frm);
		if (frm.is_new() || frm.doc.status === "Closed") return;
		frm.add_custom_button(
			__("Warranty Claim"),
			() => {
				frappe.model.open_mapped_doc({
					method: "hub_erp.service.claims.make_warranty_claim",
					frm: frm,
				});
			},
			__("Create")
		);
	},

	serial_no(frm) {
		hub_erp.service.show_coverage(frm);
	},
});
