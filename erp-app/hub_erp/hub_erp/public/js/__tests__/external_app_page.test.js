// @vitest-environment jsdom
// The Desk page script of the external app page (hub_erp/page/external_app/external_app.js), run as the browser does
// against a small fake of Desk with real jQuery, so a test reads the file that ships.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import jQuery from "jquery";
import { describe, expect, it, vi } from "vitest";

const PAGE = path.join(path.dirname(fileURLToPath(import.meta.url)), "../../../hub_erp/page/external_app/external_app.js");

const DESK = { title: "Desk", url: "https://desk.example.com/login", logo: "/assets/hub_erp/images/desk.svg" };

// page.set_title of the framework version 16 draws the title as the last breadcrumb, again on each call:
// .title-area .navbar-breadcrumbs ol > li > span.es-breadcrumbs__item > span.es-breadcrumbs__label.
function make_page() {
	const $title_area = jQuery("<div class='title-area'><nav class='navbar-breadcrumbs'><ol></ol></nav></div>");
	const $actions = jQuery("<div class='page-actions'></div>");
	const menu = [];
	const page = {
		$title_area,
		$actions,
		menu,
		body: jQuery("<div class='layout-main-section'></div>")[0],
		set_title: vi.fn((title) => {
			document.title = title;
			$title_area.find("ol").html(
				`<li><span class="es-breadcrumbs__item"><span class="es-breadcrumbs__label">${title}</span></span></li>`
			);
		}),
		clear_menu: vi.fn(() => menu.splice(0)),
		add_menu_item: vi.fn((label, action) => menu.push({ label, action })),
	};
	return page;
}

function load() {
	const page = make_page();
	const calls = [];
	const sandbox = { __: (text) => text, $: jQuery, document, window: { open: vi.fn() } };
	sandbox.frappe = {
		pages: { "external-app": {} },
		ui: { make_app_page: vi.fn(() => page) },
		get_route: () => ["external-app", "desk"],
		set_route: vi.fn(),
	};
	// The one door to the server (data/): each read waits until the test answers it (`answer` or `refuse` below).
	sandbox.hub_erp = {
		data: { read: vi.fn((first, method, args, options) => new Promise((resolve, reject) => calls.push({ method, args, options, resolve, reject }))) },
	};
	vm.createContext(sandbox);
	vm.runInContext(readFileSync(PAGE, "utf8"), sandbox, { filename: PAGE });
	const wrapper = document.createElement("div");
	const pages = sandbox.frappe.pages["external-app"];
	pages.on_page_load(wrapper);
	pages.on_page_show(wrapper);
	return { frappe: sandbox.frappe, window: sandbox.window, page, calls };
}

const settle = () => new Promise((resolve) => setTimeout(resolve));
const answer = async (calls, app) => {
	calls[0].resolve(app);
	await settle();
};
const refuse = async (calls) => {
	calls[0].reject(new Error("403"));
	await settle();
};

const home_of = (page) => page.$title_area.find(".es-breadcrumbs__item button");

describe("the external app page", () => {
	it("shows only the app's icon at the top left, named by its alt text, aria-label and the tab title", async () => {
		const { page, calls } = load();
		await answer(calls, DESK);

		const $home = home_of(page);
		const $icon = $home.find("img");
		expect($icon.attr("src")).toBe(DESK.logo);
		expect($icon.attr("alt")).toBe("Desk");
		expect($home.attr("aria-label")).toBe("Desk");
		expect($home.text()).toBe("");
		expect(document.title).toBe("Desk");
	});

	it("goes Home when the icon is clicked", async () => {
		const { frappe, page, calls } = load();
		await answer(calls, DESK);

		home_of(page).trigger("click");

		expect(frappe.set_route).toHaveBeenCalledWith("/desk");
	});

	it("puts no Home or Open in new tab button in the head, and opens the app in a new tab from the menu", async () => {
		const { window, page, calls } = load();
		await answer(calls, DESK);

		expect(page.$actions.find("button")).toHaveLength(0);
		expect(page.$title_area.find("button")).toHaveLength(1);
		expect(page.menu.map((item) => item.label)).toEqual(["Open in new tab"]);

		page.menu[0].action();

		expect(window.open).toHaveBeenCalledWith(DESK.url, "_blank");
	});

	it("shows the app's title as a Home button when the app has no icon", async () => {
		const { frappe, page, calls } = load();
		await answer(calls, { ...DESK, logo: "" });

		const $home = home_of(page);
		expect($home.text()).toBe("Desk");
		$home.trigger("click");

		expect(frappe.set_route).toHaveBeenCalledWith("/desk");
	});

	it("shows the app's title in place of an icon that does not load, and still goes Home", async () => {
		const { frappe, page, calls } = load();
		await answer(calls, DESK);

		home_of(page).find("img").trigger("error");

		const $home = home_of(page);
		expect($home.find("img")).toHaveLength(0);
		expect($home.text()).toBe("Desk");
		$home.trigger("click");

		expect(frappe.set_route).toHaveBeenCalledWith("/desk");
	});

	it("says No access when the server refuses, with no menu item and a Home button in the page", async () => {
		const { frappe, page, calls } = load();
		await refuse(calls);
		// The page says it in place: the call opens no framework dialog.
		expect(calls[0].options).toEqual({ silent: true });

		expect(page.$title_area.text()).toBe("No access");
		expect(page.menu).toEqual([]);
		const $message = jQuery(page.body).children(".external-app-message");
		expect($message.text()).toContain("You do not have access to this app.");
		$message.find("button").trigger("click");

		expect(frappe.set_route).toHaveBeenCalledWith("/desk");
	});
});
