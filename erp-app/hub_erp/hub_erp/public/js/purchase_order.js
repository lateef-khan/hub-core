// License: MIT
// The "Send to supplier" button of a draft Purchase Order (hooks.py `doctype_js`). The server builds the PO's
// Excel from the saved PO, mails it to the supplier's PO email lists and stamps the PO as sent
// (purchasing/send_to_supplier.py). It sends again when the PO was sent before.
frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.docstatus !== 0) return;
		frm.add_custom_button(__("Send to supplier"), () => {
			if (frm.doc.sent_to_supplier_on) {
				frappe.confirm(
					__("This Purchase Order was already sent on {0}. Send it again?", [
						frappe.datetime.str_to_user(frm.doc.sent_to_supplier_on),
					]),
					() => send_to_supplier(frm)
				);
			} else {
				send_to_supplier(frm);
			}
		});
	},
});

// The Excel is built from the saved PO, so a change not yet saved is saved first.
function send_to_supplier(frm) {
	const send = () =>
		hub_erp.data
			.act(
				"hub_erp.purchasing.send_to_supplier.send_to_supplier",
				{ purchase_order: frm.doc.name },
				{ clears: ["Purchase Order"], freeze: true, freeze_message: __("Sending to the supplier...") }
			)
			.then(() => {
				frappe.show_alert({ message: __("Sent to the supplier."), indicator: "green" });
				frm.reload_doc();
			});
	return frm.is_dirty() ? frm.save().then(send) : send();
}
