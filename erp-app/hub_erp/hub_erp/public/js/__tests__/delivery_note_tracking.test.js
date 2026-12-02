import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const settle = () => new Promise((resolve) => setTimeout(resolve));

// The script as the browser runs it, after form_section.js, against a small fake of Desk. `release` holds the app's bundle back.
function load({ held = false } = {}) {
	const apps = [];
	const mount = vi.fn((host, parcel, options) => {
		const app = { host, parcel, options, destroy: vi.fn() };
		apps.push(app);
		return app;
	});
	let release;
	const bundle = held ? new Promise((resolve) => (release = resolve)) : Promise.resolve();
	const frappe = { require: vi.fn(() => bundle), datetime: { str_to_user: (value) => `user:${value}` } };
	const sections = [];
	const dashboard = { parent: "dashboard", add_section: vi.fn() };
	const $ = (html) => {
		const section = { on: () => section, prependTo: (place) => sections.push({ html, place, host: {} }) };
		return section;
	};
	const loaded = runDeskScript(["form_section.js", "delivery_note_tracking.js"], {
		frappe,
		server: vi.fn().mockResolvedValue({ status: "delivered" }),
		globals: { $, hub_erp: { tracking_card: { mount } } },
	});
	return { handlers: loaded.form_handlers["Delivery Note"], frappe, server: loaded.server, hub_erp: loaded.hub_erp, apps, sections, mount, dashboard, release: () => release() };
}

// A Delivery Note form has tabs; `find(...).remove()` takes out the sections of that class, and `wrapper.querySelector` finds
// the host the section holds, as Desk's DOM would.
const form = (sections, doc) => ({
	doctype: "Delivery Note",
	doc: { name: "MAT-DN-1", ...doc },
	layout: {
		tabs: [{ wrapper: "details tab" }, { wrapper: "terms tab" }],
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

describe("the Tracking card on the Delivery Note form", () => {
	it("shows the card of the note's tracking number and Transporter, titled Tracking, at the top of the first tab", async () => {
		const { handlers, frappe, apps, sections } = load();
		handlers.refresh(form(sections, { lr_no: " 1Z999AA10123456784 ", transporter: "SUP-0007" }));
		await settle();

		expect(frappe.require).toHaveBeenCalledWith([
			"/assets/hub_erp/frontend/tracking_card/tracking_card.css",
			"/assets/hub_erp/frontend/tracking_card/tracking_card.js",
		]);
		expect(sections).toHaveLength(1);
		expect(sections[0].place).toBe("details tab");
		expect(sections[0].html).toContain('<div class="section-head">Tracking</div>');
		expect(apps).toHaveLength(1);
		expect(apps[0].host).toBe(sections[0].host);
		expect(apps[0].parcel).toEqual({ trackingNumber: "1Z999AA10123456784", carrier: "SUP-0007" });
	});

	it("asks the server's track method with GET, in place, with no dialog", async () => {
		const { handlers, apps, sections, hub_erp, server } = load();
		handlers.refresh(form(sections, { lr_no: "1Z999AA10123456784" }));
		await settle();

		await apps[0].options.call({ tracking_number: "1Z999AA10123456784", fresh: 1 });

		expect(hub_erp.data.read).toHaveBeenCalledWith("Delivery Note", "hub_erp.shipping.tracking.api.track", { tracking_number: "1Z999AA10123456784", fresh: 1 }, { type: "GET", silent: true });
		expect(server).toHaveBeenCalledOnce();
		expect(apps[0].options.formatDate("2026-12-04")).toBe("user:2026-12-04");
	});

	it("shows no card on a note with no tracking number", async () => {
		const { handlers, frappe, mount, sections } = load();
		handlers.refresh(form(sections, { lr_no: "" }));
		await settle();

		expect(frappe.require).not.toHaveBeenCalled();
		expect(mount).not.toHaveBeenCalled();
		expect(sections).toHaveLength(0);
	});

	it("takes the old card down when the form refreshes, and draws only the latest", async () => {
		const { handlers, apps, sections, release } = load({ held: true });
		const frm = form(sections, { lr_no: "1Z999AA10123456784" });
		handlers.refresh(frm);
		handlers.refresh(frm);
		release();
		await settle();

		expect(apps).toHaveLength(1);
		expect(sections).toHaveLength(1);

		frm.doc.lr_no = "";
		handlers.refresh(frm);
		await settle();
		expect(apps[0].destroy).toHaveBeenCalled();
		expect(sections).toHaveLength(0);
	});
});
