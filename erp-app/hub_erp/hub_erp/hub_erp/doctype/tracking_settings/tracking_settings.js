// License: MIT
// The Service list of the Tracking Services table is the tracking providers the installed apps list in hooks.py
// (hub_erp_tracking_providers), so the server sends the names when the form loads.
frappe.ui.form.on("Tracking Settings", {
	onload(frm) {
		const names = ["", ...(frm.doc.__onload?.provider_names || [])].join("\n");
		frm.fields_dict.tracking_services.grid.update_docfield_property("service", "options", names);
	},
});
