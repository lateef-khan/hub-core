// License: MIT
// The Customer list (hooks.py `doctype_list_js`): one search box, the first of the standard filter row, for a name, phone, email,
// serial no or order number. It asks the Customer 360 search (`hub_erp.service.customer_360.find`) and the list shows the
// customers it found; with the box empty the list is the framework's own. The framework loads this after the ERP's list script, so the ERP's
// onload runs first and stays.
//
// Inside a Chatwoot Dashboard App tab (the list framed by Chatwoot, whose origin is `frappe.boot.hub_desk_origin`), the box is filled
// with the number of the conversation's contact, as Chatwoot sends it ("+15125550142"), so the list opens on the customers of that
// number (docs/erp-app/service/customer-360.md). The server reads the number in the one form every number is stored in (phone/).
(() => {
	const settings = (frappe.listview_settings["Customer"] ||= {});
	const erpnext_onload = settings.onload;
	const FIND = "hub_erp.service.customer_360.find";
	const FIELD = "hub_customer_search";
	// What Chatwoot's Dashboard App frame is sent (`appContext`, as a JSON string) and what it posts to ask for that again.
	const APP_CONTEXT = "appContext";
	const FETCH_INFO = "chatwoot-dashboard-app:fetch-info";

	// The message listener of the list that is open now. A list that opens again drops the one of the list before it.
	let chatwoot_listener = null;

	settings.onload = (listview) => {
		if (erpnext_onload) erpnext_onload(listview);
		add_search_box(listview);
	};

	function listen_to_chatwoot(box, origin) {
		if (chatwoot_listener) window.removeEventListener("message", chatwoot_listener);

		chatwoot_listener = (event) => {
			if (event.source !== window.parent || event.origin !== origin) return;

			let message;
			try {
				message = JSON.parse(event.data);
			} catch {
				return;
			}
			if (message?.event !== APP_CONTEXT) return;

			const { conversation, contact } = message.data || {};
			// The contact of the conversation is the one Chatwoot always sends; the one of its contact store can be empty.
			const phone = conversation?.meta?.sender?.phone_number || contact?.phone_number;
			if (phone) box.set_value(phone);
		};
		window.addEventListener("message", chatwoot_listener);

		// Chatwoot sends the context when the frame has loaded, before this script exists, so the list asks for it again.
		window.parent.postMessage(FETCH_INFO, origin);
	}

	function add_search_box(listview) {
		const area = listview.filter_area;
		if (!area?.standard_filters_wrapper) return;

		// The customers the box found, or null while it asks nothing. A search that found none is [""]: no Customer has that name.
		let customers = null;

		// The framework's Data control runs `onchange` once typing pauses; the search box keeps only the newest answer.
		const searching = hub_erp.search.box({
			text: () => box.get_value(),
			ask: (query) => hub_erp.data.read("Customer", FIND, { query }),
			show: (rows) => {
				const found = rows && [...new Set(rows.map((row) => row.customer))];
				customers = found && (found.length ? found : [""]);
				area.debounced_refresh_list_view();
			},
			min_chars: hub_erp.search.min_chars("Customer", 2),
		});

		const box = listview.page.add_field(
			{
				fieldtype: "Data",
				fieldname: FIELD,
				label: __("Name, phone, email, serial, order"),
				onchange: () => searching.run(),
			},
			area.standard_filters_wrapper
		);
		area.standard_filters_wrapper.prepend(box.wrapper);
		// The framework turns every box in `fields_dict` into a filter on the field of that name, and this box is no field of Customer.
		// Out of it, the box is left alone by the framework's own filter code, and the list adds what it found to its filters here.
		delete listview.page.fields_dict[FIELD];

		const origin = frappe.boot?.hub_desk_origin;
		if (origin && window.self !== window.top) listen_to_chatwoot(box, origin);

		const filters_of = listview.get_filters_for_args.bind(listview);
		listview.get_filters_for_args = () => {
			const filters = filters_of();
			return customers ? [...filters, ["Customer", "name", "in", customers]] : filters;
		};

		// "Clear all filters" empties the standard boxes (which is `fields_dict`), so it empties this one too.
		const clear = area.clear.bind(area);
		area.clear = (...args) => {
			searching.cancel();
			customers = null;
			box.set_input("");
			return clear(...args);
		};
	}
})();
