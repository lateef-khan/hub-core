// The Desk page script of the Customer 360 page (hub_erp/page/customer_360/customer_360.js), run as the browser does
// against a small fake of Desk, so a test reads the file that ships.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { describe, expect, it, vi } from "vitest";

const PAGE = path.join(path.dirname(fileURLToPath(import.meta.url)), "../../../hub_erp/page/customer_360/customer_360.js");

function load({ route = ["customer-360"], route_options = null } = {}) {
	const app = { show: vi.fn() };
	const page = { main: { append: vi.fn() }, set_title: vi.fn(), set_secondary_action: vi.fn() };
	const mount = vi.fn(() => app);
	const sandbox = { __: (text) => text, document: { createElement: () => ({}) }, hub_erp: { customer_360: { mount } } };
	sandbox.frappe = {
		pages: { "customer-360": {} },
		ui: { make_app_page: vi.fn(() => page) },
		require: vi.fn(() => Promise.resolve()),
		get_route: () => route,
		route_options,
		set_route: vi.fn(),
		new_doc: vi.fn(),
		xcall: vi.fn().mockResolvedValue("answer"),
		model: { sync: vi.fn() },
		session: { user: "dan@example.com" },
		utils: { get_form_link: (doctype, name) => `/desk/${doctype}/${name}` },
		datetime: { str_to_user: (iso) => `user:${iso}`, get_today: () => "2026-10-22" },
	};
	vm.createContext(sandbox);
	vm.runInContext(readFileSync(PAGE, "utf8"), sandbox, { filename: PAGE });
	const wrapper = {};
	const pages = sandbox.frappe.pages["customer-360"];
	pages.on_page_load(wrapper);
	return { frappe: sandbox.frappe, pages, wrapper, app, mount, page };
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

describe("the Customer 360 page", () => {
	it("loads the page's built script and style, and shows the customer of the route once the app is up", async () => {
		const { frappe, pages, wrapper, app, page } = load({ route: ["customer-360", "Jane Alvarez"] });
		pages.on_page_show(wrapper);
		await settle();
		expect(frappe.require).toHaveBeenCalledWith([
			"/assets/hub_erp/frontend/customer_360/customer_360.css",
			"/assets/hub_erp/frontend/customer_360/customer_360.js",
		]);
		expect(app.show).toHaveBeenCalledWith(["Jane Alvarez", 1]);
		expect(page.set_title).toHaveBeenCalledWith("Customer 360: Jane Alvarez");
	});

	it("shows the customer of the route options when the route names none", async () => {
		const { pages, wrapper, app } = load({ route_options: { customer: "Marcus Lee" } });
		pages.on_page_show(wrapper);
		await settle();
		expect(app.show).toHaveBeenCalledWith(["Marcus Lee", 1]);
	});

	it("shows the search box alone for a bare address", async () => {
		const { pages, wrapper, app } = load();
		pages.on_page_show(wrapper);
		await settle();
		expect(app.show).toHaveBeenCalledWith([]);
	});

	it("gives a customer shown again a route of its own, so the app reads the customer again", async () => {
		const { pages, wrapper, app } = load({ route: ["customer-360", "Jane Alvarez"] });
		pages.on_page_show(wrapper);
		pages.on_page_show(wrapper);
		await settle();
		expect(app.show.mock.calls).toEqual([[["Jane Alvarez", 1]], [["Jane Alvarez", 2]]]);
	});

	it("gives the app the two calls of the page, and the route to a chosen customer", async () => {
		const { frappe, mount } = load();
		await settle();
		const options = mount.mock.calls[0][1];
		await options.call("find", { query: "512" });
		await options.call("get", { customer: "Jane Alvarez" });
		expect(frappe.xcall).toHaveBeenCalledWith("hub_erp.service.customer_360.find", { query: "512" });
		expect(frappe.xcall).toHaveBeenCalledWith("hub_erp.service.customer_360.get", { customer: "Jane Alvarez" });
		options.open("Marcus Lee");
		expect(frappe.set_route).toHaveBeenCalledWith("customer-360", "Marcus Lee");
	});

	it("opens the draft a step made in its form and saves nothing", async () => {
		const { frappe, mount } = load();
		await settle();
		const options = mount.mock.calls[0][1];
		expect(options.xcall).toBe(frappe.xcall);
		const draft = { doctype: "RMA", name: "new-rma-1" };
		options.openDraft(draft);
		expect(frappe.model.sync).toHaveBeenCalledWith(draft);
		expect(frappe.set_route).toHaveBeenCalledWith("Form", "RMA", "new-rma-1");
	});

	it("starts a new case for the customer and writes dates and today as Desk does", async () => {
		const { frappe, mount } = load();
		await settle();
		const options = mount.mock.calls[0][1];
		options.newCase("Jane Alvarez");
		expect(frappe.new_doc).toHaveBeenCalledWith("Issue", { customer: "Jane Alvarez" });
		options.newCase("Jane Alvarez", "F85-JA-0001");
		expect(frappe.new_doc).toHaveBeenLastCalledWith("Issue", { customer: "Jane Alvarez", serial_no: "F85-JA-0001" });
		expect([options.formatDate("2026-10-21"), options.today]).toEqual(["user:2026-10-21", "2026-10-22"]);
	});
});
