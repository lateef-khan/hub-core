// License: MIT
// The Partner Request form (shipping/partner_send.py): Send again for a request that failed, was refused or was cancelled
// (a cancelled one goes in a new request, which opens); Cancel at partner for one that is not cancelled (the partner is
// asked when it may hold the work).
frappe.ui.form.on("Partner Request", {
	refresh(frm) {
		const status = frm.doc.status;
		const run = (method, confirm) =>
			frappe.confirm(confirm, () =>
				hub_erp.data.act(`hub_erp.shipping.partner_send.${method}`, { name: frm.doc.name }, { clears: ["Partner Request"] }).then((result) =>
					method === "send_again" && result !== frm.doc.name
						? frappe.set_route("Form", "Partner Request", result)
						: frm.reload_doc()
				)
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
	},
});
