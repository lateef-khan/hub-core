import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const settle = () => new Promise((resolve) => setTimeout(resolve));

// The script as the browser runs it, against a small fake of Desk. `release` lets a test hold the app's bundle back.
function load({ held = false } = {}) {
	const apps = [];
	const mount = vi.fn((host, customer, options) => {
		const app = { host, customer, options, destroy: vi.fn() };
		apps.push(app);
		return app;
	});
	let release;
	const bundle = held ? new Promise((resolve) => (release = resolve)) : Promise.resolve();
	const frappe = {
		require: vi.fn(() => bundle),
		xcall: vi.fn().mockResolvedValue("answer"),
		set_route: vi.fn(),
		new_doc: vi.fn(),
		model: { sync: vi.fn() },
		session: { user: "dan@example.com" },
		datetime: { str_to_user: (iso) => `user:${iso}`, get_today: () => "2026-10-22" },
	};
	const hosts = [];
	const document = { createElement: () => hosts[hosts.push({ remove: vi.fn() }) - 1] };
	const loaded = runDeskScript("customer.js", { frappe, globals: { document, hub_erp: { customer_360: { mount } } } });
	return { handlers: loaded.form_handlers.Customer, frappe: loaded.frappe, apps, hosts, mount, release: () => release() };
}

const form = ({ name = "Jane Alvarez", is_new = false } = {}) => ({
	doc: { name },
	is_new: () => is_new,
	layout: { wrapper: { prepend: vi.fn() } },
});

describe("the Customer form", () => {
	it("shows the Customer 360 summary of the customer above the form's tabs once the app's script and style are loaded", async () => {
		const { handlers, frappe, apps, hosts } = load();
		const frm = form();
		handlers.refresh(frm);
		await settle();

		expect(frappe.require).toHaveBeenCalledWith([
			"/assets/hub_erp/frontend/customer_360/customer_360.css",
			"/assets/hub_erp/frontend/customer_360/customer_360.js",
		]);
		expect(frm.layout.wrapper.prepend).toHaveBeenCalledWith(hosts[0]);
		expect(apps).toHaveLength(1);
		expect([apps[0].host, apps[0].customer]).toEqual([hosts[0], "Jane Alvarez"]);
	});

	it("shows no summary on a customer that is not saved yet", async () => {
		const { handlers, frappe, mount } = load();
		const frm = form({ is_new: true });
		handlers.refresh(frm);
		await settle();

		expect(frappe.require).not.toHaveBeenCalled();
		expect(mount).not.toHaveBeenCalled();
	});

	it("draws the summary again on each refresh, so it shows the customer as saved, and takes the old one down", async () => {
		const { handlers, apps, hosts } = load();
		const frm = form();
		handlers.refresh(frm);
		await settle();
		handlers.refresh(frm);
		await settle();

		expect(apps).toHaveLength(2);
		expect(apps[0].destroy).toHaveBeenCalled();
		expect(hosts[0].remove).toHaveBeenCalled();
		expect(apps[1].destroy).not.toHaveBeenCalled();
	});

	it("takes the summary down when the form turns to a new customer", async () => {
		const { handlers, apps, hosts } = load();
		const frm = form();
		handlers.refresh(frm);
		await settle();
		frm.is_new = () => true;
		handlers.refresh(frm);
		await settle();

		expect(apps).toHaveLength(1);
		expect(apps[0].destroy).toHaveBeenCalled();
		expect(hosts[0].remove).toHaveBeenCalled();
	});

	it("draws only the summary of the latest refresh when the app's script loads slowly", async () => {
		const { handlers, apps, release } = load({ held: true });
		const frm = form();
		handlers.refresh(frm);
		frm.doc.name = "Marcus Lee";
		handlers.refresh(frm);
		release();
		await settle();

		expect(apps.map((app) => app.customer)).toEqual(["Marcus Lee"]);
	});

	it("gives the app the call of the summary, the way to open a draft, and a new case for the customer or for one unit", async () => {
		const { handlers, frappe, apps } = load();
		handlers.refresh(form());
		await settle();
		const options = apps[0].options;

		await options.call("get", { customer: "Jane Alvarez" });
		expect(frappe.xcall).toHaveBeenCalledWith("hub_erp.service.customer_360.get", { customer: "Jane Alvarez" });
		expect(options.xcall).toBe(frappe.xcall);

		const draft = { doctype: "RMA", name: "new-rma-1" };
		options.openDraft(draft);
		expect(frappe.model.sync).toHaveBeenCalledWith(draft);
		expect(frappe.set_route).toHaveBeenCalledWith("Form", "RMA", "new-rma-1");

		options.newCase("Jane Alvarez");
		expect(frappe.new_doc).toHaveBeenCalledWith("Issue", { customer: "Jane Alvarez" });
		options.newCase("Jane Alvarez", "F85-JA-0001");
		expect(frappe.new_doc).toHaveBeenLastCalledWith("Issue", { customer: "Jane Alvarez", serial_no: "F85-JA-0001" });
	});
});
