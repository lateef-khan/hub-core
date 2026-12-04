// License: MIT
// The chat of the Desk's Ask AI side panel (docs/erp-app/ask-ai/index.md). It is not a page: public/js/ask_ai.js draws the panel, loads
// this build when the panel first opens, and calls `hub_erp.ask_ai.mount(host)`, which returns `destroy`.
//
// The chat lives in the host's shadow root, with CopilotKit's stylesheet and the theme mapping (theme.css) inside it. CopilotKit's
// styles are Tailwind 4 in cascade layers, and any rule of Desk outside a layer (Bootstrap's `p`, `a`, `button`) would beat them;
// the shadow root keeps Desk's rules out and CopilotKit's in. Inherited values, the theme's custom properties among them, still
// reach inside, which is what theme.css reads. The styles come in as text (`?raw`), so this build's Tailwind 3 never reads them.
import { createApp } from "vue";

import copilotStyles from "@copilotkit/vue/styles.css?raw";
import Chat from "./Chat.vue";
import themeStyles from "./theme.css?raw";

window.hub_erp = window.hub_erp || {};
window.hub_erp.ask_ai = { mount };

function mount(host) {
	const root = host.shadowRoot || host.attachShadow({ mode: "open" });
	const style = document.createElement("style");
	style.textContent = `${copilotStyles}\n${themeStyles}`;
	const surface = document.createElement("div");
	surface.className = "hub-ask-ai-chat";
	root.replaceChildren(style, surface);

	// CopilotKit's dark look is its `dark` class; Desk's is `data-theme` on <html>.
	const followTheme = () => surface.classList.toggle("dark", document.documentElement.dataset.theme === "dark");
	followTheme();
	const watcher = new MutationObserver(followTheme);
	watcher.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

	const app = createApp(Chat);
	app.mount(surface);

	return {
		destroy: () => {
			watcher.disconnect();
			app.unmount();
			root.replaceChildren();
		},
	};
}
