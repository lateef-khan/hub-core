// License: MIT
// What every framework UI kit app of hub_erp does to start: the Desk page makes an element and calls `mountPage` with its root
// component and what Desk gives the app (shared/host.js); a part of a Desk form or dialog calls `mountPart`. The app's
// `main.js` is the only file that knows its own name.
import { createApp, h, reactive } from "vue";

import "./style.css";
import { HOST } from "./host.js";

// The framework's UI kit teleports its overlays (a Select's list, a Dialog) to this key's element. They go inside the page, where its
// styles reach them, and not to `body`.
const PORTAL_TARGET = Symbol.for("frappe-ui:portal-target");

// The class every page's element has: tailwind.config.js writes each utility under it, so nothing reaches the rest of Desk.
export const SCOPE = "hub-ui";

// `Root` gets the Desk route after the page's name as its `route` prop: `[]` is the page's first screen, `["TASK-1"]` a
// second one. Returns `show(route)`, which Desk's `on_page_show` calls, and `destroy`.
export function mountPage(Root, host, options) {
	host.classList.add("hub-page");
	// Nothing is drawn until the page says which screen (`show`), so a screen is not read twice at the start. `shown` counts the
	// times the page shows a screen: the screen is made again, so a list is read again.
	const state = reactive({ route: null, shown: 0 });
	const app = start(() => state.route && h(Root, { route: state.route, key: state.shown }), host, options);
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

// A whole website page (Field Service): drawn once, with the plugins it needs (its router). Returns `destroy`. The page's
// element is not `hub-page`: that class pads a Desk page's body, and a website page fills the screen itself.
export function mountApp(Root, host, options, plugins = []) {
	const app = start(() => h(Root), host, options, plugins);
	return { destroy: () => app.unmount() };
}

// A part of a Desk form or dialog, drawn once with `props`: the Desk script mounts it again when what it shows changes.
// Returns `destroy`.
export function mountPart(Root, host, props, options) {
	const app = start(() => h(Root, props), host, options);
	return { destroy: () => app.unmount() };
}

function start(render, host, options, plugins = []) {
	host.classList.add(SCOPE);
	const app = createApp({ render });
	plugins.forEach((plugin) => app.use(plugin));
	app.provide(HOST, {
		go: (url, { newTab = false } = {}) => {
			if (newTab) {
				window.open(url, "_blank", "noopener");
				return;
			}

			window.location.href = url;
		},
		userAgent: window.navigator.userAgent,
		now: Date.now,
		storage: window.localStorage,
		...options,
	});
	// The app and its overlays each get their own element in `host`. When they share it, an overlay's place holder can be the
	// node Vue draws a new screen before, and Vue removes it with the old screen first, so the page goes blank.
	const root = document.createElement("div");
	const portal = document.createElement("div");
	host.replaceChildren(root, portal);
	app.provide(PORTAL_TARGET, portal);
	app.mount(root);
	return app;
}
