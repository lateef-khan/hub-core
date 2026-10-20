// License: MIT
// The "Make drafts now" button on Supplier Group. It runs the ordering job (ordering/job.py) for this group in
// the background, with the settings as saved, and the server sends a message when the job is done.
frappe.ui.form.on("Supplier Group", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		frm.add_custom_button(__("Make drafts now"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save the group first. The job reads the saved group."));
				return;
			}
			frappe.call({
				method: "hub_erp.ordering.job.enqueue_make_drafts",
				args: { group: frm.doc.name },
				callback: () =>
					frappe.show_alert({
						message: __("Making the draft purchase orders. You get a message when it is done."),
						indicator: "blue",
					}),
			});
		});
	},
});
