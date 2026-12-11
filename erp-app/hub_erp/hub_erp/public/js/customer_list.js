// License: MIT
// The Customer list (hooks.py `doctype_list_js`). Its search box is the one search box of every list (`public/js/search/list_search.js`).
// The framework loads this after the ERP's list script, so the ERP's onload runs first and stays.
//
// Inside a Chatwoot Dashboard App tab (the list framed by Chatwoot, whose origin is `frappe.boot.hub_desk_origin`), the box is filled
// with the number of the conversation's contact, as Chatwoot sends it ("+15125550142"), so the list opens on the customers of that
// number (docs/erp-app/service/customer-360/chatwoot-tab.md). The server reads the number in the one form every number is stored in (phone/).
(() => {
	const settings = (frappe.listview_settings["Customer"] ||= {});
	const erpnext_onload = settings.onload;
	const APP_CONTEXT = "appContext";
	const FETCH_INFO = "chatwoot-dashboard-app:fetch-info";

	let chatwoot_listener = null;

	settings.onload = (listview) => {
		if (erpnext_onload) erpnext_onload(listview);

		const origin = frappe.boot?.hub_desk_origin;
		if (origin && window.self !== window.top && listview.hub_list_search) {
			listen_to_chatwoot(listview.hub_list_search, origin);
		}
	};

	function listen_to_chatwoot(search, origin) {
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
			const phone = conversation?.meta?.sender?.phone_number || contact?.phone_number;
			if (phone) search.set_text(phone);
		};
		window.addEventListener("message", chatwoot_listener);

		window.parent.postMessage(FETCH_INFO, origin);
	}
})();
