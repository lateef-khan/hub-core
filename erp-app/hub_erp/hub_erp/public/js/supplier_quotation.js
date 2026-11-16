// License: MIT
// The supplier's PI on a Supplier Quotation (hooks.py `doctype_js`): the Purchase Order of the PI is one of the
// supplier's, and a draft PI has a "Check again" button. Every save checks a quotation that has a Purchase Order
// (supplier_pi/quotation.py); the button saves and checks again when nothing was changed.
frappe.ui.form.on("Supplier Quotation", {
	setup(frm) {
		frm.set_query("purchase_order", () => ({
			filters: { supplier: frm.doc.supplier, docstatus: ["!=", 2] },
		}));
	},
	refresh(frm) {
		if (frm.is_new() || frm.doc.docstatus !== 0 || !frm.doc.purchase_order) return;
		frm.add_custom_button(__("Check again"), () => check_again(frm));
	},
});

// The check works on the saved quotation, so a change not yet saved is saved first (the save checks it too).
function check_again(frm) {
	if (frm.is_dirty()) return frm.save();
	return hub_erp.data
		.act(
			"hub_erp.supplier_pi.quotation.check_again",
			{ supplier_quotation: frm.doc.name },
			{ clears: ["Supplier Quotation"], freeze: true, freeze_message: __("Checking...") }
		)
		.then(() => frm.reload_doc());
}
