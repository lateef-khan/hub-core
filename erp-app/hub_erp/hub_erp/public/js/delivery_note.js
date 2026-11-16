// License: MIT
// The Delivery Note form (hooks.py `doctype_js`): a note with a line from a Warranty Claim's part shows the Case path bar
// (case_path.js). A pick sheet that waits for hand-over (a Pickup point's: `ship_queue_hand_over`) has a Hand over button:
// it submits the note when the buyer collects the goods, and the work is Collected (shipping/actions.py `hand_over_note`).
frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		if ((frm.doc.items || []).some((item) => item.warranty_claim_part)) hub_erp.service.show_case_path(frm);

		if (frm.doc.docstatus === 0 && frm.doc.ship_queue_hand_over && !frm.is_new()) {
			frm.add_custom_button(__("Hand over"), () => hand_over(frm)).addClass("btn-primary");
		}
	},
});

// The server submits the note as saved, so a form with changes is saved first.
function hand_over(frm) {
	const saved = frm.is_dirty() ? frm.save() : Promise.resolve();

	return saved
		.then(() =>
			hub_erp.data.act(
				"hub_erp.shipping.actions.hand_over_note",
				{ name: frm.doc.name },
				{ clears: ["Delivery Note", "Sales Order"], freeze: true, freeze_message: __("Handing over...") }
			)
		)
		.then(() => {
			frappe.show_alert({ message: __("Handed over."), indicator: "green" });

			return frm.reload_doc();
		});
}
