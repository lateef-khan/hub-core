// License: MIT
// The Partner menu of a partner send: the draft Delivery Note a Partner point's work goes to its partner in
// (hooks.py `doctype_js`, shipping/partner_send.py). Send again for a send that failed or was refused, and for a
// discarded (cancelled) one, which goes in a new note that opens; Cancel at partner for one the partner holds or never
// took. A user who may read Integration Requests gets Partner log: each send and cancel of the note's reference, its
// error, and Retry on a failed one.
frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		const doc = frm.doc;
		if (!doc.fulfillment_point || doc.docstatus === 1) return;

		const group = __("Partner");
		const reference = doc.partner_backorder_of || doc.name;
		const run = (method, question) =>
			new Promise((resolve) =>
				frappe.confirm(question, () =>
					resolve(hub_erp.data.act(`hub_erp.shipping.partner_send.${method}`, { delivery_note: doc.name }, { clears: ["Delivery Note"] }))
				)
			);
		// Send again answers with the note it sent: this one, or for a discarded note a new one, which opens.
		const send_again = () =>
			run("send_again", __("Send {0} to the partner again now?", [reference])).then((note) =>
				note === doc.name ? frm.reload_doc() : frappe.set_route("Form", "Delivery Note", note)
			);
		const cancel = () => run("cancel_at_partner", __("Ask the partner not to ship {0}?", [reference])).then(() => frm.reload_doc());

		const status = doc.docstatus === 2 ? "Cancelled" : doc.partner_status;
		if (["Send failed", "Refused", "Cancelled"].includes(status)) {
			frm.add_custom_button(__("Send again"), send_again, group);
		}
		if (["Queued", "Sent", "Send failed", "Refused", "Cancel failed", "Cancel refused"].includes(status)) {
			frm.add_custom_button(__("Cancel at partner"), cancel, group);
		}
		if (frappe.model.can_read("Integration Request")) {
			frm.add_custom_button(
				__("Partner log"),
				() => frappe.set_route("List", "Integration Request", { reference_doctype: "Delivery Note", request_id: reference }),
				group
			);
		}
	},
});
