// License: MIT
// The Partner Request form (shipping/partner_send.py): Send again for a request that failed, was refused or was cancelled;
// Cancel at partner for one that is not cancelled (the partner is asked when it may hold the work); and Mark cancelled, for a
// System Manager or Stock Manager, when someone cancelled with the partner another way.
frappe.ui.form.on("Partner Request", {
	refresh(frm) {
		const status = frm.doc.status;
		const run = (method, confirm) =>
			frappe.confirm(confirm, () =>
				frappe.xcall(`hub_erp.shipping.partner_send.${method}`, { name: frm.doc.name }).then(() => frm.reload_doc())
			);

		if (["Send failed", "Refused", "Cancelled"].includes(status)) {
			frm.add_custom_button(__("Send again"), () =>
				run("send_again", __("Send this request to {0} again now?", [frm.doc.partner || frm.doc.fulfillment_point]))
			).addClass("btn-primary");
		}
		if (["Queued", "Refused", "Sent", "Send failed", "Cancel failed", "Cancel refused"].includes(status)) {
			frm.add_custom_button(__("Cancel at partner"), () =>
				run("cancel_at_partner", __("Ask {0} not to ship this request?", [frm.doc.partner || frm.doc.fulfillment_point]))
			);
		}
		if (status !== "Cancelled" && frappe.user.has_role(["System Manager", "Stock Manager"])) {
			frm.add_custom_button(__("Mark cancelled"), () =>
				run("mark_cancelled", __("Did you cancel this request with the partner yourself? Hub Core records it as cancelled and calls no one."))
			);
		}
	},
});
