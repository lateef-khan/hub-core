import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function load({ dealer = false } = {}) {
	const service = { show_glance: vi.fn() };
	const set_route = vi.fn();
	const xcall = vi.fn(() => Promise.resolve(dealer));
	const loaded = runDeskScript("customer.js", { globals: { hub_erp: { service } }, frappe: { set_route, xcall } });
	return { handlers: loaded.form_handlers.Customer, service, set_route, xcall };
}

const form = ({ is_new = false, customer_group = "Retail" } = {}) => ({
	doc: { name: "Jane Alvarez", customer_group },
	is_new: () => is_new,
	add_custom_button: vi.fn(),
	toggle_display: vi.fn(),
});

describe("the Customer form", () => {
	it("shows the strip", () => {
		const { handlers, service } = load();
		const frm = form();
		handlers.refresh(frm);
		expect(service.show_glance).toHaveBeenCalledWith(frm, "Jane Alvarez", {});
	});

	it("has View > Customer 360, which opens the page for this customer", () => {
		const { handlers, set_route } = load();
		const frm = form();
		handlers.refresh(frm);
		const [label, click, group] = frm.add_custom_button.mock.calls[0];
		expect([label, group]).toEqual(["Customer 360", "View"]);
		click();
		expect(set_route).toHaveBeenCalledWith("customer-360", "Jane Alvarez");
	});

	it("has no Customer 360 button on a customer that is not saved yet", () => {
		const { handlers } = load();
		const frm = form({ is_new: true });
		handlers.refresh(frm);
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});
});

describe("the Preferred Contractors section of the Customer form", () => {
	it("shows for a Customer of the dealer group", async () => {
		const { handlers, xcall } = load({ dealer: true });
		const frm = form({ customer_group: "Dealers" });
		handlers.refresh(frm);
		await Promise.resolve();
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.dealers.api.is_dealer_group", { group: "Dealers" });
		expect(frm.toggle_display.mock.calls).toEqual([
			["preferred_contractors_section", false],
			["preferred_contractors_section", true],
		]);
	});

	it("stays hidden for a Customer of another group", async () => {
		const { handlers } = load({ dealer: false });
		const frm = form({ customer_group: "Retail" });
		handlers.refresh(frm);
		await Promise.resolve();
		expect(frm.toggle_display.mock.calls).toEqual([["preferred_contractors_section", false]]);
	});

	it("stays hidden, and asks nothing, for a Customer with no group", () => {
		const { handlers, xcall } = load({ dealer: true });
		const frm = form({ customer_group: "" });
		handlers.refresh(frm);
		expect(xcall).not.toHaveBeenCalled();
		expect(frm.toggle_display.mock.calls).toEqual([["preferred_contractors_section", false]]);
	});

	it("follows the group when a person changes it", async () => {
		const { handlers } = load({ dealer: true });
		const frm = form({ customer_group: "Dealers" });
		handlers.customer_group(frm);
		await Promise.resolve();
		expect(frm.toggle_display).toHaveBeenLastCalledWith("preferred_contractors_section", true);
	});
});
