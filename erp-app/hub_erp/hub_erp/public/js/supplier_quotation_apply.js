// License: MIT
// The "Apply" button of a supplier's PI, a Supplier Quotation that has a Purchase Order (hooks.py
// `doctype_js`). The server writes the accepted prices, quantities and links to the draft PO and confirms it
// when every line is settled (purchasing/pi_apply.py). It refuses while a line says "Ask supplier".
frappe.ui.form.on("Supplier Quotation", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.docstatus === 2 || !frm.doc.purchase_order) return;
		frm.add_custom_button(__("Apply"), () => apply_pi(frm));
	},
});

// Apply reads the saved PI, so a change not yet saved is saved first.
function apply_pi(frm) {
	const apply = () =>
		hub_erp.data
			.act(
				"hub_erp.purchasing.pi_apply.apply_pi",
				{ supplier_quotation: frm.doc.name },
				{ clears: ["Supplier Quotation", "Purchase Order", "Item Price"], freeze: true, freeze_message: __("Applying the PI...") }
			)
			.then((applied) => {
				frappe.show_alert({ message: summary(applied), indicator: applied.open.length ? "orange" : "green" });
				frm.reload_doc();
			});
	return frm.is_dirty() ? frm.save().then(apply) : apply();
}

function summary({ prices, lines, open, confirmed }) {
	const done = __("{0} new prices, {1} PO lines changed.", [prices, lines]);
	if (confirmed) return done + " " + __("The Purchase Order is confirmed.");
	return done + " " + __("Still to decide: {0}.", [open.join(", ")]);
}
