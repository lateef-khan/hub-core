import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function load() {
	const service = { show_glance: vi.fn() };
	const set_route = vi.fn();
	const loaded = runDeskScript("customer.js", { globals: { hub_erp: { service } }, frappe: { set_route } });
	return { handlers: loaded.form_handlers.Customer, service, set_route };
}

const form = ({ is_new = false } = {}) => ({ doc: { name: "Jane Alvarez" }, is_new: () => is_new, add_custom_button: vi.fn() });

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
