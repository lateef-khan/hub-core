// @vitest-environment jsdom
// The Ask AI side panel of the Desk (ask_ai.js), run as the browser does against a small fake of Desk: the button in each page's
// top bar, the panel it opens, the page the panel is about, and what the browser remembers. The chat inside is the framework UI kit
// part's, with its own tests (frontend/src/pages/ask_ai/); here it is a stand-in.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import $ from "jquery";
import { afterEach, describe, expect, it, vi } from "vitest";

const SCRIPT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "ask_ai.js");

function deskPage() {
	const page = document.createElement("div");
	page.className = "page-container";
	page.innerHTML = `<div class="page-head"><div class="standard-items-section">
		<button id="small-search-button"></button><div class="page-actions"></div></div></div>`;
	document.body.append(page);
	return page;
}

async function load({ route = ["Workspaces", "Home"], stored = {}, docs = {} } = {}) {
	const storage = new Map(Object.entries(stored));
	const shortcuts = {};
	const chat = { destroy: vi.fn() };
	const mount = vi.fn(() => chat);
	const routeChange = [];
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
		matchMedia: () => ({ matches: false }),
		hub_erp: { ask_ai: { mount } },
		frappe: {
			get_route: () => route,
			router: { on: (event, handler) => event === "change" && routeChange.push(handler) },
			require: vi.fn(() => Promise.resolve()),
			utils: { icon: (name) => `<svg data-icon="${name}"></svg>`, is_mac: () => false },
			ui: { keys: { add_shortcut: (options) => (shortcuts[options.shortcut] = options), get_shortcut_label: (key) => (key === "shift+ctrl+space" ? "Shift+Ctrl+Space" : key) } },
		},
	};
	vm.createContext(sandbox);
	vm.runInContext(readFileSync(SCRIPT, "utf8"), sandbox, { filename: SCRIPT });
	const page = deskPage();
	$(document).trigger("page-change", page);
	await Promise.resolve();
	await Promise.resolve();

	const go = async (next, { samePage = false } = {}) => {
		route = next;
		if (!samePage) $(document).trigger("page-change", page);
		routeChange.forEach((handler) => handler());
		await Promise.resolve();
	};
	const show = (next) => go(next);
	const move = (next) => go(next, { samePage: true });
	return { page, storage, shortcuts, mount, chat, frappe: sandbox.frappe, console: sandbox.console, show, move };
}

const panel = () => document.querySelector(".hub-ask-ai-panel");
const button = (page) => page.querySelector(".hub-ask-ai-button");
const isOpen = () => document.body.classList.contains("hub-ask-ai-open") && !panel().hidden;

async function click(element) {
	element.click();
	await Promise.resolve();
	await Promise.resolve();
}

afterEach(() => {
	$(document).off();
	document.body.className = "";
	document.body.innerHTML = "";
});

describe("the Ask AI button", () => {
	it("sits in the top bar of every Desk page, named Ask AI with its shortcut", async () => {
		const { page } = await load();

		expect(button(page).getAttribute("aria-label")).toBe("Ask AI");
		expect(button(page).title).toBe("Ask AI (Shift+Ctrl+Space)");
		expect(button(page).nextElementSibling.id).toBe("small-search-button");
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
});

describe("the Ask AI panel", () => {
	it("is closed at first", async () => {
		await load();

		expect(isOpen()).toBe(false);
	});

	it("opens from the button, loads the chat once, and closes from its close button", async () => {
		const { page, mount, frappe } = await load();

		await click(button(page));
		await click(panel().querySelector(".hub-ask-ai-close"));
		await click(button(page));

		expect(isOpen()).toBe(true);
		expect(frappe.require).toHaveBeenCalledTimes(1);
		expect(frappe.require.mock.calls[0][0]).toEqual(["/assets/hub_erp/frontend/ask_ai/ask_ai.js"]);
		expect(mount).toHaveBeenCalledTimes(1);
		expect(panel().contains(mount.mock.calls[0][0])).toBe(true);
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
		await Promise.resolve();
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

	it("has a history button that does nothing yet and says so", async () => {
		await load();

		const history = panel().querySelector(".hub-ask-ai-history");

		expect(history.disabled).toBe(true);
		expect(history.title).toBe("Chat history comes later");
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
