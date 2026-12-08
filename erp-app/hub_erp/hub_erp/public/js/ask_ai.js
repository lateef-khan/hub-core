// License: MIT
// The Ask AI side panel of the Desk (docs/erp-app/ask-ai/index.md): a button in each page's top bar (and Ctrl+Shift+Space) opens a panel on the
// right, and the page gets narrower so the panel covers nothing (public/css/ask_ai.css). The button is hidden while the panel is open. The panel's header is drawn here, with
// Desk's own buttons and icons: the title, the page it is about ("About: Sales Order SO-0123"), a history button that does
// nothing yet, and close. The chat under it is CopilotKit's, built in frontend/src/pages/ask_ai/ and loaded the first time the panel
// opens. On a site connected to Agno it sends each question to the site's Ask AI route (hub_erp/ask_ai/api.py); on any other site
// nothing the user types leaves the browser. The page it is about is only shown.
//
// The framework version 16 has no hook for the top bar: each page draws its own `.standard-items-section` (as for the
// camera button, scan_camera_button.js), so the button is added to a page when Desk shows it.
(() => {
	// Free in the framework, the ERP, CRM and Webshop (Ctrl+J is the framework's Jump to field) and in the common browsers. Desk
	// writes a key with Shift as `shift+ctrl+<key>`, and Ctrl is Cmd on a Mac.
	const SHORTCUT = "shift+ctrl+space";
	const OPEN_KEY = "hub_erp.ask_ai.open";
	const CHAT = "/assets/hub_erp/frontend/ask_ai/ask_ai.js";
	// Desk's form route for a record not saved yet ends in a name it made up: `new-sales-order-abcdef`.
	const NEW_NAME = "new-";

	let panel = null;
	let chat = null;

	function label() {
		return `${__("Ask AI")} (${frappe.ui.keys.get_shortcut_label(SHORTCUT)})`;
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

		const history = icon_button("hub-ask-ai-history", "history", __("Chat history comes later"));
		history.disabled = true;
		const close = icon_button("hub-ask-ai-close", "x", __("Close"));
		close.addEventListener("click", () => set_open(false));
		head.append(titles, history, close);

		const body = document.createElement("div");
		body.className = "hub-ask-ai-chat-host";
		panel.append(head, body);
		document.body.append(panel);
		show_about();
	}

	// The record or list the user has open, from Desk's route: only shown, never sent.
	function about_text() {
		const [view, doctype, name] = frappe.get_route() || [];
		if (view === "Form" && doctype && name) {
			const doc = locals[doctype]?.[name];
			const unsaved = doc ? Boolean(doc.__islocal) : name.startsWith(NEW_NAME);
			return unsaved ? __("About: New {0}", [__(doctype)]) : __("About: {0} {1}", [__(doctype), name]);
		}

		if (["List", "Report", "Tree", "Kanban", "Calendar", "Gantt", "Map", "Image", "Dashboard"].includes(view) && doctype) {
			return __("About: {0}", [__(doctype)]);
		}

		return "";
	}

	function show_about() {
		const about = panel.querySelector(".hub-ask-ai-about");
		about.textContent = about_text();
		about.hidden = !about.textContent;
	}

	function load_chat() {
		if (chat) return;

		chat = frappe
			.require([CHAT])
			.then(() => hub_erp.ask_ai.mount(panel.querySelector(".hub-ask-ai-chat-host")))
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
		document.body.classList.toggle("hub-ask-ai-open", open);
		localStorage.setItem(OPEN_KEY, open ? "1" : "0");
		// The button is hidden while the panel is open: the panel's close button (or the shortcut) closes it. Focus on the button
		// moves to that close button, so it is not lost with the button.
		const had_focus = document.activeElement?.classList.contains("hub-ask-ai-button");
		document.querySelectorAll(".hub-ask-ai-button").forEach((button) => (button.hidden = open));
		if (open && had_focus) panel.querySelector(".hub-ask-ai-close").focus();
		if (open) load_chat();
	}

	function add_button(wrapper) {
		const section = wrapper?.querySelector?.(".standard-items-section");
		if (!section || section.querySelector(".hub-ask-ai-button")) return;

		const button = document.createElement("button");
		button.type = "button";
		// The framework's own search button's markup (`page.html`), so it has the same size, colour and rounded background.
		button.className = "btn-reset search-bar hub-ask-ai-button";
		button.title = label();
		button.setAttribute("aria-label", __("Ask AI"));
		button.hidden = is_open();
		button.innerHTML = `<span class="search-icon">${frappe.utils.icon("sparkles", "sm")}</span>`;
		button.addEventListener("click", () => set_open(true));
		section.prepend(button);
	}

	function on_page(page) {
		if (!panel) {
			make_panel();
			if (localStorage.getItem(OPEN_KEY) === "1") set_open(true);
		}

		add_button(page);
	}

	frappe.ui.keys.add_shortcut({
		shortcut: SHORTCUT,
		action: () => set_open(!is_open()),
		description: __("Ask AI"),
		ignore_inputs: true,
	});

	$(document).on("page-change", (_event, page) => on_page(page));
	$(document).on("form-refresh", (_event, frm) => {
		if (frm?.wrapper) add_button(frm.wrapper);
		if (panel) show_about();
	});
	frappe.router.on("change", () => panel && show_about());
})();
