// License: MIT
// The button of Shop Finished Good Filter Settings.
// "Set filters" opens the framework's filter picker (the one a list view and a Number Card use) on Item and keeps the picks,
// in the framework's filter format, in the page. The server checks them when the settings are saved.
frappe.ui.form.on("Shop Finished Good Filter Settings", {
	set_filters(frm) {
		frappe.model.with_doctype("Item", () => {
			const dialog = new frappe.ui.Dialog({
				title: __("Only items matching"),
				fields: [{ fieldtype: "HTML", fieldname: "filters" }],
				primary_action_label: __("Set filters"),
				primary_action() {
					// A filter is [doctype, fieldname, operator, value, hidden]: the first four are what the shop reads.
					const filters = dialog.filter_group.get_filters().map((filter) => filter.slice(0, 4));
					frm.set_value("filters", filters.length ? JSON.stringify(filters) : "");
					dialog.hide();
				},
			});
			dialog.filter_group = new frappe.ui.FilterGroup({
				parent: dialog.get_field("filters").$wrapper,
				doctype: "Item",
				on_change: () => {},
			});
			if (frm.doc.filters) {
				dialog.filter_group.add_filters_to_filter_group(JSON.parse(frm.doc.filters));
			}
			dialog.show();
		});
	},
});
