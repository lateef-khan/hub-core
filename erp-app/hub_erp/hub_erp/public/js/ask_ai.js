(() => {
	const SHORTCUT = "shift+ctrl+space";
	const OPEN_KEY = "hub_erp.ask_ai.open";
	const FULL_KEY = "hub_erp.ask_ai.full";
	const CHAT = "/assets/hub_erp/frontend/ask_ai/ask_ai.js";
	const AGENTS = "hub_erp.ask_ai.api.agents";
	const NARROW = "(max-width: 767px)";
	const NEW_NAME = "new-";
	const VIEWS = new Set(["List", "Report", "Tree", "Kanban", "Calendar", "Gantt", "Map", "Image", "Dashboard"]);

	const on_desk = Boolean(window.frappe?.router);
	const narrow = matchMedia(NARROW);

	let ask = null;
	let panel = null;
	let chat = null;

	function label() {
		return frappe.ui?.keys ? `${__("Ask AI")} (${frappe.ui.keys.get_shortcut_label(SHORTCUT)})` : __("Ask AI");
	}

	function icon_button(css_class, icon, text) {
		const button = document.createElement("button");
		button.type = "button";
		button.className = `btn btn-default icon-btn ${css_class}`;
		button.title = text;
		button.setAttribute("aria-label", text);
		button.innerHTML = frappe.utils.icon(icon, "sm");
		return button;
	}

	function make_panel() {
		panel = document.createElement("aside");
		panel.className = "hub-ask-ai-panel";
		panel.setAttribute("aria-label", __("Ask AI"));
		panel.hidden = true;

		const head = document.createElement("div");
		head.className = "hub-ask-ai-head";
		const titles = document.createElement("div");
		titles.className = "hub-ask-ai-titles";
		const title = document.createElement("div");
		title.className = "hub-ask-ai-title";
		title.textContent = __("Ask AI");
		const about = document.createElement("div");
		about.className = "hub-ask-ai-about";
		titles.append(title, about);

		const expand = icon_button("hub-ask-ai-expand", "maximize-2", __("Full page"));
		expand.addEventListener("click", () => set_expanded(!expanded()));
		const close = icon_button("hub-ask-ai-close", "x", __("Close"));
		close.addEventListener("click", () => set_open(false));
		head.append(titles, expand, close);

		const body = document.createElement("div");
		body.className = "hub-ask-ai-chat-host";
		panel.append(head, body);
		document.body.append(panel);
		narrow.addEventListener?.("change", show_layout);
		show_about();
		show_layout();
	}

	function open_page() {
		if (!on_desk) return null;

		const [view, doctype, name] = frappe.get_route() || [];
		if (view === "Form" && doctype && name) {
			const doc = locals[doctype]?.[name];
			const unsaved = doc ? Boolean(doc.__islocal) : name.startsWith(NEW_NAME);
			return unsaved ? { doctype, unsaved: true } : { doctype, name };
		}

		if (VIEWS.has(view) && doctype) {
			return { doctype, view: view === "List" && name ? name : view };
		}

		return null;
	}

	function about_text() {
		const page = open_page();
		if (!page) return "";
		if (page.name) return __("About: {0} {1}", [__(page.doctype), page.name]);

		return page.unsaved ? __("About: New {0}", [__(page.doctype)]) : __("About: {0}", [__(page.doctype)]);
	}

	function page_context() {
		const page = open_page();
		if (!page) return "";
		if (page.name) return `${page.doctype} ${page.name}`;

		return page.unsaved ? `new ${page.doctype}` : `${page.doctype} ${page.view}`;
	}

	function show_about() {
		const about = panel.querySelector(".hub-ask-ai-about");
		about.textContent = about_text();
		about.hidden = !about.textContent;
		const page = page_context();
		chat?.then((mounted) => mounted?.setPage(page));
	}

	function expanded() {
		return localStorage.getItem(FULL_KEY) === "1";
	}

	function must_be_full() {
		return !ask.desk || narrow.matches;
	}

	function is_full() {
		return must_be_full() || expanded();
	}

	function show_layout() {
		const full = is_full();
		const open = is_open();
		const expand = panel.querySelector(".hub-ask-ai-expand");
		const text = expanded() ? __("Side panel") : __("Full page");

		panel.classList.toggle("hub-ask-ai-full", full);
		document.body.classList.toggle("hub-ask-ai-open", open && !full);
		document.body.classList.toggle("hub-ask-ai-full-open", open && full);
		expand.hidden = must_be_full();
		expand.title = text;
		expand.setAttribute("aria-label", text);
		expand.innerHTML = frappe.utils.icon(expanded() ? "minimize-2" : "maximize-2", "sm");
		chat?.then((mounted) => mounted?.setFull(full));
	}

	function set_expanded(value) {
		localStorage.setItem(FULL_KEY, value ? "1" : "0");
		show_layout();
	}

	function load_script() {
		if (frappe.require) return frappe.require([CHAT]);

		return new Promise((resolve, reject) => {
			const script = document.createElement("script");
			script.src = `${CHAT}?v=${window._version_number || ""}`;
			script.onload = resolve;
			script.onerror = () => reject(new Error(`${CHAT} did not load`));
			document.head.append(script);
		});
	}

	function load_chat() {
		if (chat) return;

		chat = load_script()
			.then(() =>
				hub_erp.ask_ai.mount(panel.querySelector(".hub-ask-ai-chat-host"), {
					agents: ask.agents,
					connected: ask.connected,
					full: is_full(),
					page: page_context(),
				}),
			)
			.catch((error) => {
				chat = null;
				console.error(error);
			});
	}

	function is_open() {
		return !!panel && !panel.hidden;
	}

	function set_open(open) {
		if (!panel) make_panel();
		panel.hidden = !open;
		localStorage.setItem(OPEN_KEY, open ? "1" : "0");
		const had_focus = document.activeElement?.classList.contains("hub-ask-ai-button");
		document.querySelectorAll(".hub-ask-ai-button").forEach((button) => (button.hidden = open));
		show_layout();
		if (open && had_focus) panel.querySelector(".hub-ask-ai-close").focus();
		if (open) load_chat();
	}

	function make_button(css_class, inner) {
		const button = document.createElement("button");
		button.type = "button";
		button.className = `${css_class} hub-ask-ai-button`;
		button.title = label();
		button.setAttribute("aria-label", __("Ask AI"));
		button.hidden = is_open();
		button.innerHTML = inner;
		button.addEventListener("click", () => set_open(true));
		return button;
	}

	function add_top_bar_button(wrapper) {
		const section = wrapper?.querySelector?.(".standard-items-section");
		if (!section || section.querySelector(".hub-ask-ai-button")) return;

		section.prepend(make_button("btn-reset search-bar", `<span class="search-icon">${frappe.utils.icon("sparkles", "sm")}</span>`));
	}

	function add_apps_screen_button() {
		const notifications = document.querySelector(".desktop-navbar .desktop-notifications");
		if (!notifications || notifications.parentElement.querySelector(".hub-ask-ai-button")) return;

		notifications.before(make_button("btn-reset nav-link text-muted", frappe.utils.icon("sparkles", "md")));
	}

	function add_website_button() {
		const items = document.querySelector(".navbar .navbar-nav.ml-auto");
		if (!items || items.querySelector(".hub-ask-ai-button")) return;

		const item = document.createElement("li");
		item.className = "nav-item";
		item.append(make_button("btn-reset nav-link", `${frappe.utils.icon("sparkles", "sm")} ${__("Ask AI")}`));
		items.prepend(item);
	}

	function on_page(page) {
		if (!ask) return;

		if (!panel) {
			make_panel();
			if (localStorage.getItem(OPEN_KEY) === "1") set_open(true);
		}

		if (on_desk) {
			add_top_bar_button(page);
			add_apps_screen_button();
		} else {
			add_website_button();
		}
	}

	function start(answer) {
		if (!answer?.agents?.length) return;

		ask = answer;
		if (on_desk) {
			document.querySelectorAll(".page-container").forEach((page) => on_page(page));
		}
		on_page(null);
	}

	function when_page_ready(answer) {
		if (document.readyState === "loading") {
			document.addEventListener("DOMContentLoaded", () => start(answer), { once: true });
		} else {
			start(answer);
		}
	}

	if (!on_desk && !frappe.is_user_logged_in?.()) return;

	if (frappe.ui?.keys) {
		frappe.ui.keys.add_shortcut({
			shortcut: SHORTCUT,
			action: () => ask && set_open(!is_open()),
			description: __("Ask AI"),
			ignore_inputs: true,
		});
	}

	$(document).on("page-change", (_event, page) => on_page(page));
	$(document).on("desktop_screen", () => on_page(null));
	$(document).on("form-refresh", (_event, frm) => {
		if (ask && frm?.wrapper) add_top_bar_button(frm.wrapper);
		if (panel) show_about();
	});
	frappe.router?.on("change", () => panel && show_about());

	hub_erp.data
		.read("hub:ask-ai", AGENTS, {}, { silent: true, type: "GET" })
		.then(when_page_ready)
		.catch((error) => console.error(error));
})();
