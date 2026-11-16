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
			// The job writes Items with frappe.db.set_value, which sends no list_update: only the 5-minute keep time clears them.
			hub_erp.data.act("hub_erp.usage.job.enqueue_recompute", {}, { clears: [] }).then(() =>
				frappe.show_alert({
					message: __("Recomputing usage. You get a message when it is done."),
					indicator: "blue",
				})
			);
		});
	},
});
