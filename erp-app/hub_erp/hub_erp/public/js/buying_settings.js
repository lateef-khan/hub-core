// License: MIT
// The "Recompute usage" button on Buying Settings. It runs the usage job (usage/job.py) in the
// background, with the settings as saved, and the server sends a message when the job is done.
frappe.ui.form.on("Buying Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Recompute usage"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save the settings first. The job reads the saved settings."));
				return;
			}
			frappe.call({
				method: "hub_erp.usage.job.enqueue_recompute",
				callback: () =>
					frappe.show_alert({
						message: __("Recomputing usage. You get a message when it is done."),
						indicator: "blue",
					}),
			});
		});
	},
});
