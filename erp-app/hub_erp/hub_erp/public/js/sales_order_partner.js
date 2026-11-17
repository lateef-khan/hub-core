// License: MIT
// The Sales Order's Partner menu (hooks.py `doctype_js`, shipping/partner_send.py). Each partner request's reference and
// status are on its lines (Partner Request, Partner Status). Send again for a request that failed, was refused or was
// cancelled (a cancelled one goes in a new request); Cancel at partner for one the partner holds or never took. A user
// who may read Integration Requests gets Partner log: each send and cancel, its error, and Retry on a failed one.
frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;

		const requests = new Map();
		for (const row of frm.doc.items || []) {
			if (row.fulfillment_partner_request) requests.set(row.fulfillment_partner_request, row.fulfillment_partner_status);
		}
		if (!requests.size) return;

		const group = __("Partner");
		const run = (method, request, question) =>
			new Promise((resolve) =>
				frappe.confirm(question, () =>
					resolve(
						hub_erp.data
							.act(`hub_erp.shipping.partner_send.${method}`, { sales_order: frm.doc.name, request_id: request }, { clears: ["Sales Order"] })
							.then(() => frm.reload_doc())
					)
				)
			);

		for (const [request, status] of requests) {
			if (["Send failed", "Refused", "Cancelled"].includes(status)) {
				frm.add_custom_button(
					`${request}: ${__("Send again")}`,
					() => run("send_again", request, __("Send {0} to the partner again now?", [request])),
					group
				);
			}
			if (["Queued", "Sent", "Send failed", "Refused", "Cancel failed", "Cancel refused"].includes(status)) {
				frm.add_custom_button(
					`${request}: ${__("Cancel at partner")}`,
					() => run("cancel_at_partner", request, __("Ask the partner not to ship {0}?", [request])),
					group
				);
			}
		}
		if (frappe.model.can_read("Integration Request")) {
			frm.add_custom_button(
				__("Partner log"),
				() => frappe.set_route("List", "Integration Request", { reference_doctype: "Sales Order", reference_docname: frm.doc.name }),
				group
			);
		}
	},
});
