// License: MIT
// The Customer list (hooks.py `doctype_list_js`): one search box, the first of the standard filter row, for a name, phone, email,
// serial no or order number. It asks the Customer 360 search (`hub_erp.service.customer_360.find`) and the list shows the
// customers it found; with the box empty the list is Frappe's own. Frappe loads this after ERPNext's list script, so ERPNext's
// onload runs first and stays.
(() => {
	const settings = (frappe.listview_settings["Customer"] ||= {});
	const erpnext_onload = settings.onload;
	const FIND = "hub_erp.service.customer_360.find";
	const FIELD = "hub_customer_search";
	// The server answers nothing for less, and a list is no place to cut the matches at ten as the picker does.
	const MIN_LENGTH = 2;
	const LIMIT = 200;
	const PAUSE_MS = 300;

	settings.onload = (listview) => {
		if (erpnext_onload) erpnext_onload(listview);
		add_search_box(listview);
	};

	function add_search_box(listview) {
		const area = listview.filter_area;
		if (!area || !area.standard_filters_wrapper) return;

		// The customers the box found, or null while it asks nothing. A search that found none is [""]: no Customer has that name.
		let customers = null;
		let latest = 0;

		const search = frappe.utils.debounce(async () => {
			const mine = ++latest;
			const query = (box.get_value() || "").trim();

			let found = null;
			if (query.length >= MIN_LENGTH) {
				try {
					const rows = await frappe.xcall(FIND, { query, limit: LIMIT });
					found = [...new Set(rows.map((row) => row.customer))];
				} catch {
					// frappe.xcall has already told the person; the list stays as it was.
					return;
				}
			}
			if (mine !== latest) return;

			customers = found && (found.length ? found : [""]);
			area.debounced_refresh_list_view();
		}, PAUSE_MS);

		const box = listview.page.add_field(
			{
				fieldtype: "Data",
				fieldname: FIELD,
				label: __("Name, phone, email, serial, order"),
				onchange: search,
			},
			area.standard_filters_wrapper
		);
		area.standard_filters_wrapper.prepend(box.wrapper);
		// Frappe turns every box in `fields_dict` into a filter on the field of that name, and this box is no field of Customer.
		// Out of it, the box is left alone by Frappe's own filter code, and the list adds what it found to its filters here.
		delete listview.page.fields_dict[FIELD];

		const filters_of = listview.get_filters_for_args.bind(listview);
		listview.get_filters_for_args = () => {
			const filters = filters_of();
			return customers ? [...filters, ["Customer", "name", "in", customers]] : filters;
		};

		// "Clear all filters" empties the standard boxes (which is `fields_dict`), so it empties this one too.
		const clear = area.clear.bind(area);
		area.clear = (...args) => {
			latest++;
			customers = null;
			box.set_input("");
			return clear(...args);
		};
	}
})();
