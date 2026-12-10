// License: MIT
import { createApp, h, reactive } from "vue";

import copilotStyles from "@copilotkit/vue/styles.css?raw";
import AskAiChat from "./AskAiChat.vue";
import panelStyles from "./panel.css?raw";
import themeStyles from "./theme.css?raw";

window.hub_erp = window.hub_erp || {};
window.hub_erp.ask_ai = { mount };

function mount(host, { agents, connected, full, page = "" }) {
	const root = host.shadowRoot || host.attachShadow({ mode: "open" });
	const style = document.createElement("style");
	style.textContent = `${copilotStyles}\n${themeStyles}\n${panelStyles}`;
	const surface = document.createElement("div");
	surface.className = "hub-ask-ai-chat";
	root.replaceChildren(style, surface);

	const followTheme = () => surface.classList.toggle("dark", document.documentElement.dataset.theme === "dark");
	followTheme();
	const watcher = new MutationObserver(followTheme);
	watcher.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

	const shown = reactive({ full, page });
	const app = createApp({ render: () => h(AskAiChat, { agents, connected, full: shown.full, page: shown.page }) });
	app.mount(surface);

	return {
		setFull: (value) => {
			shown.full = value;
		},
		setPage: (value) => {
			shown.page = value;
		},
		destroy: () => {
			watcher.disconnect();
			app.unmount();
			root.replaceChildren();
		},
	};
}
