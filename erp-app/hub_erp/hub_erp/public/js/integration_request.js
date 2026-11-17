// License: MIT
// The Integration Request form (hooks.py `doctype_js`): Retry on a failed request whose service has a retry, such as a
// partner send or cancel (integration_request/retry.py). It goes again under the same Request ID.
frappe.ui.form.on("Integration Request", {
	refresh(frm) {
		if (!frm.doc.__onload?.retry) return;

		frm.add_custom_button(__("Retry"), () =>
			new Promise((resolve) =>
				frappe.confirm(__("Try {0} again now?", [frm.doc.request_id || frm.doc.name]), () =>
					resolve(
						hub_erp.data
							.act("hub_erp.integration_request.retry.retry", { name: frm.doc.name }, { clears: ["Integration Request", "Sales Order"] })
							.then(() => frm.reload_doc())
					)
				)
			)
		).addClass("btn-primary");
	},
});
