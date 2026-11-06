// License: MIT
// Field Service: the website page `/field-service` (hub_erp/www/field-service.html), a Vue app built with frappe-ui. The page has
// the element `field-service` and the boot data `field-service-boot`; this starts the app on them. `window.hub_erp.field_service.mount`
// is the same start, for a test: `options` is what shared/host.js lists (`call`, `request`, `user`, `boot`, `storage`, `go`,
// `now`), and `history` the router's (the browser's by default, under /field-service).
import { createRouter, createWebHistory } from "vue-router";

import { mountApp } from "../../shared/mount.js";
import App from "./App.vue";
import { followDevice, setTheme } from "./lib/theme.js";
import { pageOptions } from "./lib/page_options.js";
import { CONTRACTOR_ROUTES } from "./lib/sections.js";
import { routes } from "./routes.js";

export const BASE = "/field-service";

export function mount(host, options) {
	const router = createRouter({ history: options.history || createWebHistory(BASE), routes });
	// Purchase Orders, Invoices and More are a contractor user's; anyone else's address for them opens the job list.
	router.beforeEach((to) => (CONTRACTOR_ROUTES.includes(to.name) && !options.boot?.is_contractor ? { name: "jobs" } : true));
	setTheme(options.boot?.desk_theme);
	return mountApp(App, host, options, [router]);
}

window.hub_erp = window.hub_erp || {};
window.hub_erp.field_service = { mount };

const host = document.getElementById("field-service");
if (host) {
	const options = pageOptions();
	followDevice();
	mount(host, options);
}
