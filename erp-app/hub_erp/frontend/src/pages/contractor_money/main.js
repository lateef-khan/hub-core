// License: MIT
// The Purchase Orders and Purchase Invoices pages of a contractor user: ERPNext's own portal rows `/purchase-orders` and
// `/purchase-invoices`, and the page of one record under each (`hub_erp/www/contractor_money.html`, which `service/contractors/
// money_page.py` serves at those addresses). A Vue app built with frappe-ui, inside ERPNext's portal. The page has the element
// `contractor-money` and the boot data `contractor-money-boot`; this starts the app on them. `window.hub_erp.contractor_money.mount`
// is the same start, for a test: `options` is what shared/host.js lists (`request`, `user`, `boot`, `storage`, `go`, `now`), and
// `history` the router's (the browser's by default).
import { createRouter, createWebHistory } from "vue-router";

import { mountApp } from "../../shared/mount.js";
import { pageOptions } from "../field_service/lib/page_options.js";
import App from "./App.vue";
import { routes } from "./routes.js";

export function mount(host, options) {
	const router = createRouter({ history: options.history || createWebHistory(), routes });
	return mountApp(App, host, options, [router]);
}

window.hub_erp = window.hub_erp || {};
window.hub_erp.contractor_money = { mount };

// Frappe's page writes `frappe.csrf_token` after the page's own scripts (templates/base.html), and a signed-in user's session refuses
// a call without it (HTTP 400). So the app starts when the page has been read, not when this script runs. A call also reads the token
// as it goes out (field_service/lib/page_options.js). Returns `destroy`.
export function start(doc = document, frappe = window.frappe, fetcher = undefined) {
	let app;
	const run = () => {
		const host = doc.getElementById("contractor-money");
		if (!host) return;

		const options = pageOptions(doc, frappe, fetcher, "contractor-money-boot");
		app = mount(host, options);
	};

	if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", run, { once: true });
	else run();

	return { destroy: () => app?.destroy() };
}

start();
