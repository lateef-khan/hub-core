// License: MIT
// Cancelling a Warranty Coverage voids it, and a void needs a reason. When the coverage has none yet, Cancel asks
// for it, saves it on the coverage, and then goes on with the cancel; closing the question stops the cancel.
frappe.ui.form.on("Warranty Coverage", {
	before_cancel(frm) {
		if ((frm.doc.void_reason || "").trim()) {
			return;
		}
		return new Promise((resolve) => {
			let answered = false;
			const dialog = new frappe.ui.Dialog({
				title: __("Void this coverage"),
				fields: [{ fieldname: "reason", fieldtype: "Small Text", label: __("Void Reason"), reqd: 1 }],
				primary_action_label: __("Void"),
				primary_action(values) {
					answered = true;
					dialog.hide();
					frappe
						.xcall("frappe.client.set_value", {
							doctype: frm.doctype,
							name: frm.docname,
							fieldname: "void_reason",
							value: values.reason,
						})
						.then(() => resolve());
				},
			});
			dialog.onhide = () => {
				if (!answered) {
					frappe.validated = false;
					resolve();
				}
			};
			dialog.show();
		});
	},
});
