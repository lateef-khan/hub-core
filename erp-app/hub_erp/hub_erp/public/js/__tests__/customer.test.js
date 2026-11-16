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
		set_route: vi.fn(),
		new_doc: vi.fn(),
		model: { sync: vi.fn() },
		session: { user: "dan@example.com" },
		datetime: { str_to_user: (iso) => `user:${iso}`, get_today: () => "2026-10-22" },
	};
	// The page as `place_section` (the real file, as `doctype_js` loads it first) leaves it: the sections it put on the form, and where.
	const sections = [];
	const $ = (html) => {
		const section = { on: () => section, prependTo: (place) => sections.push({ html, place, host: {} }) };
		return section;
	};
	const loaded = runDeskScript(["form_section.js", "customer.js"], {
		frappe,
		server: vi.fn().mockResolvedValue("answer"),
		globals: { $, hub_erp: { customer_360: { mount } } },
	});
	return { handlers: loaded.form_handlers.Customer, frappe: loaded.frappe, server: loaded.server, apps, sections, mount, release: () => release() };
}

// A Customer form has tabs; the summary goes above them, at the top of the form's layout. `find(...).remove()` takes out the
// sections of that class, and `wrapper.querySelector` finds the host the section holds, as Desk's DOM would.
const form = (sections, { name = "Jane Alvarez", is_new = false } = {}) => ({
	doc: { name },
	is_new: () => is_new,
	layout: {
		tabs: [{ wrapper: "first tab" }, { wrapper: "second tab" }],
		wrapper: {
			find: (selector) => ({
				remove: () => {
					for (let i = sections.length - 1; i >= 0; i--) if (sections[i].html.includes(selector.slice(1))) sections.splice(i, 1);
				},
			}),
		},
	},
	wrapper: { querySelector: (selector) => sections.find((section) => section.html.includes(selector.split(".").pop()))?.host },
});

describe("the Customer form", () => {
	it("shows the Customer 360 summary of the customer above the form's tabs, with no title, once the app's script and style are loaded", async () => {
		const { handlers, frappe, apps, sections } = load();
		const frm = form(sections);
		handlers.refresh(frm);
		await settle();

		expect(frappe.require).toHaveBeenCalledWith([
			"/assets/hub_erp/frontend/customer_360/customer_360.css",
			"/assets/hub_erp/frontend/customer_360/customer_360.js",
		]);
		expect(sections).toHaveLength(1);
		expect(sections[0].place).toBe(frm.layout.wrapper);
		expect(sections[0].html).not.toContain("section-head");
		expect(apps).toHaveLength(1);
		expect([apps[0].host, apps[0].customer]).toEqual([sections[0].host, "Jane Alvarez"]);
	});

	it("shows no summary on a customer that is not saved yet", async () => {
		const { handlers, frappe, mount, sections } = load();
		handlers.refresh(form(sections, { is_new: true }));
		await settle();

		expect(frappe.require).not.toHaveBeenCalled();
		expect(mount).not.toHaveBeenCalled();
		expect(sections).toEqual([]);
	});

	it("draws the summary again on each refresh, so it shows the customer as saved, and takes the old one down", async () => {
		const { handlers, apps, sections } = load();
		const frm = form(sections);
		handlers.refresh(frm);
		await settle();
		handlers.refresh(frm);
		await settle();

		expect(apps).toHaveLength(2);
		expect(apps[0].destroy).toHaveBeenCalled();
		expect(apps[1].destroy).not.toHaveBeenCalled();
		expect(sections).toHaveLength(1);
		expect(apps[1].host).toBe(sections[0].host);
	});

	it("takes the summary down when the form turns to a new customer", async () => {
		const { handlers, apps, sections } = load();
		const frm = form(sections);
		handlers.refresh(frm);
		await settle();
		frm.is_new = () => true;
		handlers.refresh(frm);
		await settle();

		expect(apps).toHaveLength(1);
		expect(apps[0].destroy).toHaveBeenCalled();
		expect(sections).toEqual([]);
	});

	it("draws only the summary of the latest refresh when the app's script loads slowly", async () => {
		const { handlers, apps, sections, release } = load({ held: true });
		const frm = form(sections);
		handlers.refresh(frm);
		frm.doc.name = "Marcus Lee";
		handlers.refresh(frm);
		release();
		await settle();

		expect(apps.map((app) => app.customer)).toEqual(["Marcus Lee"]);
		expect(sections).toHaveLength(1);
	});

	it("gives the app the call of the summary, the way to open a draft, and a new case for the customer or for one unit", async () => {
		const { handlers, frappe, server, apps, sections } = load();
		handlers.refresh(form(sections));
		await settle();
		const options = apps[0].options;

		await expect(options.call("get", { customer: "Jane Alvarez" })).resolves.toBe("answer");
		expect(server).toHaveBeenCalledWith("hub_erp.service.customer_360.get", { customer: "Jane Alvarez" });
		await options.xcall("hub_erp.service.claims.make_warranty_claim", { source_name: "ISS-1" });
		expect(server).toHaveBeenLastCalledWith("hub_erp.service.claims.make_warranty_claim", { source_name: "ISS-1" });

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
