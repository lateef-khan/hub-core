// License: MIT
// The "Publish now" button of Shop Catalog Settings. It runs the catalog rule (shop/catalog_rule.py) over every Item in
// the background, with the settings as saved, and the server sends a message with the counts when it is done.
frappe.ui.form.on("Shop Catalog Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Publish now"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save the settings first. The job reads the saved settings."));
				return;
			}
			frappe.call({
				method: "hub_erp.shop.catalog_rule.enqueue_publish_now",
				callback: () =>
					frappe.show_alert({
						message: __("Publishing the catalog. You get a message when it is done."),
						indicator: "blue",
					}),
			});
		}).addClass("btn-primary");
		frappe.realtime.off("shop_catalog_publish_done");
		frappe.realtime.on("shop_catalog_publish_done", () => frm.reload_doc());
	},
});
