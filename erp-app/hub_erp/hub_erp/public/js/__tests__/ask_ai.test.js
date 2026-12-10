// @vitest-environment jsdom
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import $ from "jquery";
import { afterEach, describe, expect, it, vi } from "vitest";

const SCRIPT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "ask_ai.js");
const CHAT = "/assets/hub_erp/frontend/ask_ai/ask_ai.js";
const HELPER = { name: "helper", title: "Helper" };

function deskPage() {
	const page = document.createElement("div");
	page.className = "page-container";
	page.innerHTML = `<div class="page-head"><div class="standard-items-section">
		<button id="small-search-button"></button><div class="page-actions"></div></div></div>`;
	document.body.append(page);
	return page;
}

function appsScreen() {
	const header = document.createElement("header");
	header.className = "desktop-navbar";
	header.innerHTML = `<div class="flex"><button class="desktop-cloud-settings"></button>
		<div class="desktop-notifications"></div><div class="desktop-avatar"></div></div>`;
	document.body.append(header);
	return header;
}

function websiteNavbar() {
	const navbar = document.createElement("nav");
	navbar.className = "navbar";
	navbar.innerHTML = `<ul class="mr-auto navbar-nav"></ul><ul class="ml-auto navbar-nav"><li class="nav-item">Me</li></ul>`;
	document.body.append(navbar);
	return navbar;
}

async function settle() {
	for (let turn = 0; turn < 5; turn++) await Promise.resolve();
}

async function load({
	route = ["Workspaces", "Home"],
	stored = {},
	docs = {},
	agents = [HELPER],
	desk = true,
	connected = true,
	website = false,
	narrow = false,
	signedIn = true,
} = {}) {
	const storage = new Map(Object.entries(stored));
	const shortcuts = {};
	const chat = { destroy: vi.fn(), setFull: vi.fn(), setPage: vi.fn() };
	const mount = vi.fn(() => chat);
	const routeChange = [];
	const read = vi.fn(() => Promise.resolve({ agents, desk, connected }));
	const frappe = {
		utils: { icon: (name) => `<svg data-icon="${name}"></svg>`, is_mac: () => false },
		is_user_logged_in: () => signedIn,
		ui: {},
	};
	if (!website) {
		Object.assign(frappe, {
			get_route: () => route,
			router: { on: (event, handler) => event === "change" && routeChange.push(handler) },
			require: vi.fn(() => Promise.resolve()),
		});
		frappe.ui.keys = {
			add_shortcut: (options) => (shortcuts[options.shortcut] = options),
			get_shortcut_label: (key) => (key === "shift+ctrl+space" ? "Shift+Ctrl+Space" : key),
		};
	}
	const sandbox = {
		__: (text, args) => (args ? text.replace(/\{(\d+)\}/g, (_, i) => args[i]) : text),
		$,
		console: { error: vi.fn() },
		document,
		locals: docs,
		localStorage: {
			getItem: (key) => (storage.has(key) ? storage.get(key) : null),
			setItem: (key, value) => storage.set(key, String(value)),
		},
		matchMedia: () => ({ matches: narrow, addEventListener: () => {} }),
		hub_erp: { ask_ai: { mount }, data: { read } },
		frappe,
		_version_number: "v-1",
	};
	sandbox.window = sandbox;
	vm.createContext(sandbox);
	const page = website ? websiteNavbar() : deskPage();
	vm.runInContext(readFileSync(SCRIPT, "utf8"), sandbox, { filename: SCRIPT });
	if (!website) $(document).trigger("page-change", page);
	await settle();

	const go = async (next, { samePage = false } = {}) => {
		route = next;
		if (!samePage) $(document).trigger("page-change", page);
		routeChange.forEach((handler) => handler());
		await settle();
	};
	const show = (next) => go(next);
	const move = (next) => go(next, { samePage: true });
	return { page, storage, shortcuts, mount, chat, read, frappe, console: sandbox.console, show, move };
}

const panel = () => document.querySelector(".hub-ask-ai-panel");
const button = (where = document) => where.querySelector(".hub-ask-ai-button");
const isOpen = () => Boolean(panel()) && !panel().hidden;
const isSidePanel = () => isOpen() && document.body.classList.contains("hub-ask-ai-open") && !panel().classList.contains("hub-ask-ai-full");
const isFullPage = () => isOpen() && document.body.classList.contains("hub-ask-ai-full-open") && panel().classList.contains("hub-ask-ai-full");
const expand = () => panel().querySelector(".hub-ask-ai-expand");

async function click(element) {
	element.click();
	await settle();
}

async function loadChatScript() {
	const script = document.head.querySelector(`script[src^="${CHAT}"]`);
	script.dispatchEvent(new Event("load"));
	await settle();
	return script;
}

afterEach(() => {
	$(document).off();
	document.body.className = "";
	document.body.innerHTML = "";
	document.head.innerHTML = "";
});

describe("the Ask AI button", () => {
	it("sits in the top bar of every Desk page, named Ask AI with its shortcut", async () => {
		const { page, read } = await load();

		expect(read).toHaveBeenCalledWith("hub:ask-ai", "hub_erp.ask_ai.api.agents", {}, { silent: true, type: "GET" });
		expect(button(page).getAttribute("aria-label")).toBe("Ask AI");
		expect(button(page).title).toBe("Ask AI (Shift+Ctrl+Space)");
		expect(button(page).nextElementSibling.id).toBe("small-search-button");
	});

	it("is not there for a person none of whose roles may use an agent", async () => {
		const { page, shortcuts } = await load({ agents: [] });

		shortcuts["shift+ctrl+space"].action();

		expect(button(page)).toBeNull();
		expect(panel()).toBeNull();
	});

	it("is added once, however often the page is shown", async () => {
		const { page, show } = await load();

		await show(["List", "Item", "List"]);
		await show(["List", "Item", "List"]);

		expect(page.querySelectorAll(".hub-ask-ai-button")).toHaveLength(1);
	});

	it("is hidden while the panel is open, and back when the panel's close button closes it", async () => {
		const { page } = await load();
		button(page).focus();

		await click(button(page));
		const hiddenWhileOpen = button(page).hidden;
		const focusedWhileOpen = document.activeElement;
		await click(panel().querySelector(".hub-ask-ai-close"));

		expect(hiddenWhileOpen).toBe(true);
		expect(focusedWhileOpen).toBe(panel().querySelector(".hub-ask-ai-close"));
		expect(button(page).hidden).toBe(false);
	});

	it("is hidden on a page first shown while the panel is open", async () => {
		const { shortcuts } = await load();
		shortcuts["shift+ctrl+space"].action();

		const next = deskPage();
		$(document).trigger("page-change", next);

		expect(button(next).hidden).toBe(true);
	});

	it("sits in the apps screen's bar, before the bell", async () => {
		await load();
		const header = appsScreen();

		$(document).trigger("desktop_screen", { desktop: {} });

		expect(button(header).nextElementSibling.classList.contains("desktop-notifications")).toBe(true);
	});

	it("sits in the website's top bar for a signed-in person", async () => {
		const { page } = await load({ website: true });

		expect(button(page).textContent.trim()).toBe("Ask AI");
		expect(page.querySelector(".ml-auto").firstElementChild.contains(button(page))).toBe(true);
	});
});

describe("the Ask AI panel", () => {
	it("is closed at first", async () => {
		await load();

		expect(isOpen()).toBe(false);
	});

	it("opens from the button, loads the chat once with the person's agents, and closes from its close button", async () => {
		const agents = [HELPER, { name: "buyer", title: "Buyer" }];
		const { page, mount, frappe } = await load({ agents });

		await click(button(page));
		await click(panel().querySelector(".hub-ask-ai-close"));
		await click(button(page));

		expect(isSidePanel()).toBe(true);
		expect(frappe.require).toHaveBeenCalledTimes(1);
		expect(frappe.require.mock.calls[0][0]).toEqual([CHAT]);
		expect(mount).toHaveBeenCalledTimes(1);
		expect(panel().contains(mount.mock.calls[0][0])).toBe(true);
		expect(mount.mock.calls[0][1]).toEqual({ agents, connected: true, full: false, page: "" });
	});

	it("tries to load the chat again on the next open when loading it failed", async () => {
		const { page, mount, frappe, console } = await load();
		const failure = new Error("asset not found");
		frappe.require.mockImplementationOnce(() => Promise.reject(failure));

		await click(button(page));
		await click(panel().querySelector(".hub-ask-ai-close"));
		await click(button(page));

		expect(console.error).toHaveBeenCalledWith(failure);
		expect(frappe.require).toHaveBeenCalledTimes(2);
		expect(mount).toHaveBeenCalledTimes(1);
	});

	it("opens and closes with Ctrl+Shift+Space", async () => {
		const { shortcuts } = await load();

		shortcuts["shift+ctrl+space"].action();
		await settle();
		expect(isOpen()).toBe(true);

		shortcuts["shift+ctrl+space"].action();
		expect(isOpen()).toBe(false);
		expect(shortcuts["shift+ctrl+space"].ignore_inputs).toBe(true);
	});

	it("is open again after a reload when it was left open", async () => {
		const first = await load();
		await click(button(first.page));
		document.body.innerHTML = "";
		$(document).off();

		await load({ stored: Object.fromEntries(first.storage) });

		expect(isOpen()).toBe(true);
	});

	it("is closed after a reload when it was closed", async () => {
		const first = await load();
		await click(button(first.page));
		await click(panel().querySelector(".hub-ask-ai-close"));
		document.body.innerHTML = "";
		$(document).off();

		await load({ stored: Object.fromEntries(first.storage) });

		expect(isOpen()).toBe(false);
	});
});

describe("the full page", () => {
	it("is what the side panel becomes when the person expands it, and the chat is told", async () => {
		const { page, chat } = await load();
		await click(button(page));

		await click(expand());

		expect(isFullPage()).toBe(true);
		expect(expand().title).toBe("Side panel");
		expect(chat.setFull).toHaveBeenLastCalledWith(true);
	});

	it("goes back to the side panel", async () => {
		const { page, chat } = await load();
		await click(button(page));
		await click(expand());

		await click(expand());

		expect(isSidePanel()).toBe(true);
		expect(chat.setFull).toHaveBeenLastCalledWith(false);
	});

	it("is kept after a reload when the person left it expanded", async () => {
		const first = await load();
		await click(button(first.page));
		await click(expand());
		document.body.innerHTML = "";
		$(document).off();

		const { mount } = await load({ stored: Object.fromEntries(first.storage) });
		await settle();

		expect(isFullPage()).toBe(true);
		expect(mount.mock.calls[0][1].full).toBe(true);
	});

	it("is how the chat opens on a small screen, which has no side panel to go back to", async () => {
		const { page, mount } = await load({ narrow: true });

		await click(button(page));

		expect(isFullPage()).toBe(true);
		expect(expand().hidden).toBe(true);
		expect(mount.mock.calls[0][1].full).toBe(true);
	});

	it("is how the chat opens for a person without the Desk, which has no side panel to go back to", async () => {
		const { page, mount } = await load({ website: true, desk: false });

		await click(button(page));
		const script = await loadChatScript();

		expect(isFullPage()).toBe(true);
		expect(expand().hidden).toBe(true);
		expect(script.getAttribute("src")).toBe(`${CHAT}?v=v-1`);
		expect(mount.mock.calls[0][1]).toEqual({ agents: [HELPER], connected: true, full: true, page: "" });
	});

	it("is not forced on a person with the Desk who opens the chat on the website", async () => {
		const { page } = await load({ website: true, desk: true });

		await click(button(page));

		expect(isSidePanel()).toBe(true);
		expect(expand().hidden).toBe(false);
	});
});

describe("what the panel says it is about", () => {
	const about = () => panel().querySelector(".hub-ask-ai-about");

	it("names the record of an open form", async () => {
		await load({ route: ["Form", "Sales Order", "SO-0123"] });

		expect(about().textContent).toBe("About: Sales Order SO-0123");
	});

	it("names the DocType of an open list", async () => {
		await load({ route: ["List", "Sales Order", "List"] });

		expect(about().textContent).toBe("About: Sales Order");
	});

	it("names a new record that is not saved yet as new", async () => {
		await load({ route: ["Form", "Sales Order", "new-sales-order-abcdef"] });

		expect(about().textContent).toBe("About: New Sales Order");
	});

	it("names a saved record whose name starts with new- by its name", async () => {
		await load({ route: ["Form", "Item", "new-widget"], docs: { Item: { "new-widget": { name: "new-widget" } } } });

		expect(about().textContent).toBe("About: Item new-widget");
	});

	it("names a saved record whose name starts with new- by its name once the form has loaded it", async () => {
		const docs = {};
		const { page, move } = await load({ route: ["List", "Item", "List"], docs });

		await move(["Form", "Item", "new-widget"]);
		docs.Item = { "new-widget": { name: "new-widget" } };
		$(document).trigger("form-refresh", { wrapper: page });

		expect(about().textContent).toBe("About: Item new-widget");
	});

	it("names an open record that is not saved yet as new", async () => {
		await load({ route: ["Form", "Item", "new-item-abcdef"], docs: { Item: { "new-item-abcdef": { __islocal: 1 } } } });

		expect(about().textContent).toBe("About: New Item");
	});

	it("is hidden on a page that is not about a DocType", async () => {
		await load({ route: ["Workspaces", "Home"] });

		expect(about().hidden).toBe(true);
	});

	it("follows the user to the next page", async () => {
		const { show } = await load({ route: ["List", "Sales Order", "List"] });

		await show(["Form", "Customer", "CUST-0001"]);

		expect(about().textContent).toBe("About: Customer CUST-0001");
	});

	it("follows the user to the next record of the same form", async () => {
		const { move } = await load({ route: ["Form", "Sales Order", "SO-0001"] });

		await move(["Form", "Sales Order", "SO-0002"]);

		expect(about().textContent).toBe("About: Sales Order SO-0002");
	});

	it("names a new record by its name once it is saved", async () => {
		const { move } = await load({ route: ["Form", "Sales Order", "new-sales-order-abcdef"] });

		await move(["Form", "Sales Order", "SO-0003"]);

		expect(about().textContent).toBe("About: Sales Order SO-0003");
	});
});

describe("what the panel tells the chat about the page", () => {
	const open = async (options) => {
		const loaded = await load(options);
		await click(button(loaded.page));
		return loaded;
	};

	it("gives the record's DocType and name when the chat opens on a form", async () => {
		const { mount } = await open({ route: ["Form", "Sales Order", "SO-0123"] });

		expect(mount.mock.calls[0][1].page).toBe("Sales Order SO-0123");
	});

	it("gives new and the DocType for a record that is not saved yet", async () => {
		const { mount } = await open({ route: ["Form", "Sales Order", "new-sales-order-abcdef"] });

		expect(mount.mock.calls[0][1].page).toBe("new Sales Order");
	});

	it("gives the DocType and the view for a list", async () => {
		const { mount } = await open({ route: ["List", "Sales Order", "List"] });

		expect(mount.mock.calls[0][1].page).toBe("Sales Order List");
	});

	it("gives the DocType and the view for a report", async () => {
		const { mount } = await open({ route: ["List", "Sales Order", "Report"] });

		expect(mount.mock.calls[0][1].page).toBe("Sales Order Report");
	});

	it("gives the DocType and the view for a tree", async () => {
		const { mount } = await open({ route: ["Tree", "Account"] });

		expect(mount.mock.calls[0][1].page).toBe("Account Tree");
	});

	it("gives nothing on a page that is not about a DocType", async () => {
		const { mount } = await open({ route: ["Workspaces", "Home"] });

		expect(mount.mock.calls[0][1].page).toBe("");
	});

	it("gives nothing on the website", async () => {
		const { mount } = await open({ website: true });
		await loadChatScript();

		expect(mount.mock.calls[0][1].page).toBe("");
	});

	it("gives the next page to the open chat when the person moves", async () => {
		const { show, chat } = await open({ route: ["List", "Sales Order", "List"] });

		await show(["Form", "Customer", "CUST-0001"]);

		expect(chat.setPage).toHaveBeenLastCalledWith("Customer CUST-0001");
	});

	it("gives nothing once the person moves to a page that is not about a DocType", async () => {
		const { show, chat } = await open({ route: ["Form", "Sales Order", "SO-0123"] });

		await show(["Workspaces", "Home"]);

		expect(chat.setPage).toHaveBeenLastCalledWith("");
	});
});
