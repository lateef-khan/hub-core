// License: MIT
// The technician's phone page: a Vue app built with frappe-ui. The Desk page `my-visits` calls `hub_erp.my_visits.mount`.
import { createApp, h, reactive } from "vue";

import "./style.css";
import App from "./App.vue";
import { HOST } from "./context.js";

// `frappe-ui` teleports its overlays (a Select's list, a Dialog) to this key's element. They go inside the page, where its
// styles reach them, and not to `body`.
const PORTAL_TARGET = Symbol.for("frappe-ui:portal-target");

// `host` is the element the page made. `options`: `call(method, args)` runs one of hub_erp.service.phone_visit's calls, `open(task)`
// goes to a visit (the list with no task), `user`, and `storage` for the timer. `go(url)` follows a tel: or maps link.
export function mount(host, options) {
	host.classList.add("hub-visits");
	// Nothing is drawn until the page says which screen (`show`), so the list is not read twice at the start. `shown` counts the
	// times the page shows a screen: the screen is made again, so the list is read again.
	const state = reactive({ route: null, shown: 0 });
	const app = createApp({ render: () => state.route && h(App, { route: state.route, key: state.shown }) });
	app.provide(HOST, {
		go: (url) => {
			window.location.href = url;
		},
		now: Date.now,
		storage: window.localStorage,
		...options,
	});
	app.provide(PORTAL_TARGET, host);
	app.mount(host);
	return {
		// The Desk route after `my-visits`: `[]` is the list, `["TASK-2026-00001"]` one visit. A visit shown again, as when the person
		// comes back to the page, keeps what they typed; the list is read again.
		show: (route) => {
			if (!route.length || route.join("/") !== state.route?.join("/")) state.shown += 1;
			state.route = route;
		},
		destroy: () => app.unmount(),
	};
}

window.hub_erp = window.hub_erp || {};
window.hub_erp.my_visits = { mount };
