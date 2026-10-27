// License: MIT
// The Delivery Note form (hooks.py `doctype_js`): a note with a line from a Warranty Claim's part shows the Case path bar
// (case_path.js).
frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		if ((frm.doc.items || []).some((item) => item.warranty_claim_part)) hub_erp.service.show_case_path(frm);
	},
});
