// License: MIT
// The buttons of Shop Catalog Settings.
// "Publish now" runs the catalog rule (shop/catalog_rule.py) over every Item in the background, with the settings as
// saved, and the server sends a message with the counts when it is done.
// "Set item filters" and "Set BOM filters" in a row open the framework's filter picker (the one a list view and a Number Card
// use) on Item and keep the picks, in the framework's filter format, in the row. The server checks them when the settings are saved.
frappe.ui.form.on("Shop Catalog Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Publish now"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save the settings first. The job reads the saved settings."));
				return;
			}
			// The job changes Items later; the framework's change messages clear what is kept of them then.
			hub_erp.data.act("hub_erp.shop.catalog_rule.enqueue_publish_now", {}, { clears: [] }).then(() =>
				frappe.show_alert({
					message: __("Publishing the catalog. You get a message when it is done."),
					indicator: "blue",
				})
			);
		}).addClass("btn-primary");
	},
});

function pick_filters(cdt, cdn, fieldname, title) {
	const row = locals[cdt][cdn];
	frappe.model.with_doctype("Item", () => {
		const dialog = new frappe.ui.Dialog({
			title,
			fields: [{ fieldtype: "HTML", fieldname: "filters" }],
			primary_action_label: __("Set filters"),
			primary_action() {
				// A filter is [doctype, fieldname, operator, value, hidden]: the first four are what the rule reads.
				const filters = dialog.filter_group.get_filters().map((filter) => filter.slice(0, 4));
				frappe.model.set_value(cdt, cdn, fieldname, filters.length ? JSON.stringify(filters) : "");
				dialog.hide();
			},
		});
		dialog.filter_group = new frappe.ui.FilterGroup({
			parent: dialog.get_field("filters").$wrapper,
			doctype: "Item",
			on_change: () => {},
		});
		const saved = row[fieldname];
		if (saved) {
			dialog.filter_group.add_filters_to_filter_group(JSON.parse(saved));
		}
		dialog.show();
	});
}

frappe.ui.form.on("Shop Catalog Row", {
	set_item_filters(frm, cdt, cdn) {
		pick_filters(cdt, cdn, "item_filters", __("Only items matching"));
	},
	set_parent_filters(frm, cdt, cdn) {
		pick_filters(cdt, cdn, "parent_filters", __("Only items in the BOM of items matching"));
	},
});
