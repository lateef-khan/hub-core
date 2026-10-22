// License: MIT
// What every frappe-ui page of hub_erp does to start: the Desk page makes an element and calls `mountPage` with its root
// component and what Desk gives the app (shared/host.js). The page's `main.js` is the only file that knows its own name.
import { createApp, h, reactive } from "vue";

import "./style.css";
import { HOST } from "./host.js";

// frappe-ui teleports its overlays (a Select's list, a Dialog) to this key's element. They go inside the page, where its
// styles reach them, and not to `body`.
const PORTAL_TARGET = Symbol.for("frappe-ui:portal-target");

// The class every page's element has: tailwind.config.js writes each utility under it, so nothing reaches the rest of Desk.
export const SCOPE = "hub-ui";

// `Root` gets the Desk route after the page's name as its `route` prop: `[]` is the page's first screen, `["TASK-1"]` a
// second one. Returns `show(route)`, which Desk's `on_page_show` calls, and `destroy`.
export function mountPage(Root, host, options) {
	host.classList.add(SCOPE, "hub-page");
	// Nothing is drawn until the page says which screen (`show`), so a screen is not read twice at the start. `shown` counts the
	// times the page shows a screen: the screen is made again, so a list is read again.
	const state = reactive({ route: null, shown: 0 });
	const app = createApp({ render: () => state.route && h(Root, { route: state.route, key: state.shown }) });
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
		// A second screen shown again, as when the person comes back to the page, keeps what they typed; the first screen is
		// made again.
		show: (route) => {
			if (!route.length || route.join("/") !== state.route?.join("/")) state.shown += 1;
			state.route = route;
		},
		destroy: () => app.unmount(),
	};
}
