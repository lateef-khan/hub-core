import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const FORM = "../../hub_erp/doctype/contractor_offer/contractor_offer.js";

function refreshed(status) {
	const confirms = [];
	const xcall = vi.fn(async () => status);
	const { form_handlers } = runDeskScript(FORM, {
		globals: { __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]), },
		frappe: { xcall, confirm: (message, onYes) => confirms.push({ message, onYes }) },
	});
	const frm = { doc: { name: "OFFER-1", status, contractor: "Acme Repair" }, add_custom_button: vi.fn(() => ({ addClass: vi.fn() })), reload_doc: vi.fn() };
	form_handlers["Contractor Offer"].refresh(frm);
	return { frm, xcall, confirms };
}

const press = (frm, label) => frm.add_custom_button.mock.calls.find(([name]) => name === label)[1]();

describe("the Contractor Offer form", () => {
	it("has Accept, Decline and Withdraw while the offer is open", () => {
		const { frm } = refreshed("Offered");

		expect(frm.add_custom_button.mock.calls.map(([label]) => label)).toEqual(["Accept", "Decline", "Withdraw"]);
	});

	it.each(["Accepted", "Declined", "Expired", "Withdrawn"])("has no button once the offer is %s", (status) => {
		const { frm } = refreshed(status);

		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});

	it("asks before it withdraws, then withdraws the offer and reads the form again", async () => {
		const { frm, xcall, confirms } = refreshed("Offered");

		press(frm, "Withdraw");
		expect(confirms[0].message).toBe("Withdraw the offer to Acme Repair? The visit goes on the Needs a Person list.");
		expect(xcall).not.toHaveBeenCalled();
		await confirms[0].onYes();

		expect(xcall).toHaveBeenCalledWith("hub_erp.service.contractors.offers.withdraw_by_staff", { offer: "OFFER-1" });
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});
});
