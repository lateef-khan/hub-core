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
	// What Chatwoot's Dashboard App frame is sent (`appContext`, as a JSON string) and what it posts to ask for that again.
	const APP_CONTEXT = "appContext";
	const FETCH_INFO = "chatwoot-dashboard-app:fetch-info";

	// The message listener of the list that is open now. A list that opens again drops the one of the list before it.
	let chatwoot_listener = null;

	settings.onload = (listview) => {
		if (erpnext_onload) erpnext_onload(listview);

		const origin = frappe.boot?.hub_desk_origin;
		// A company that keeps the Customer list on its filter boxes has no search box to fill.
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
			// The contact of the conversation is the one Chatwoot always sends; the one of its contact store can be empty.
			const phone = conversation?.meta?.sender?.phone_number || contact?.phone_number;
			if (phone) search.set_text(phone);
		};
		window.addEventListener("message", chatwoot_listener);

		// Chatwoot sends the context when the frame has loaded, before this script exists, so the list asks for it again.
		window.parent.postMessage(FETCH_INFO, origin);
	}
})();
