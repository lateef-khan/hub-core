// License: MIT
// The "Geocode all addresses" button on Geolocation Settings (geolocation/geocoding/geocode_all.py). It asks the provider for every
// Address that has no point for its text yet, in the background.
frappe.ui.form.on("Geolocation Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Geocode all addresses"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save the settings first. The job reads the saved settings."));
				return;
			}

			frappe.call({
				method: "hub_erp.geolocation.geocoding.geocode_all.enqueue_geocode_all",
				callback: () =>
					frappe.show_alert({
						message: __("Geocoding the addresses in the background. Open an Address to see its point."),
						indicator: "blue",
					}),
			});
		});
	},
});
