import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const FORM = "../../hub_erp/doctype/assignment_offer/assignment_offer.js";

function refreshed(status, partyType = "Supplier") {
	const confirms = [];
	const prompts = [];
	const server = vi.fn(async () => status);
	const { form_handlers } = runDeskScript(FORM, {
		globals: { __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]), },
		server,
		frappe: { confirm: (message, onYes) => confirms.push({ message, onYes }), prompt: (field, onSubmit, title, label) => prompts.push({ field, onSubmit, title, label }) },
	});
	const frm = { doc: { name: "OFFER-1", status, party_type: partyType, party: "Acme Repair", estimate_hours: 1.5 }, add_custom_button: vi.fn(() => ({ addClass: vi.fn() })), reload_doc: vi.fn() };
	form_handlers["Assignment Offer"].refresh(frm);
	return { frm, server, confirms, prompts };
}

const press = (frm, label) => frm.add_custom_button.mock.calls.find(([name]) => name === label)[1]();

describe("the Assignment Offer form", () => {
	it("has Accept, Decline, Withdraw and Change Hours while the offer is open", () => {
		const { frm } = refreshed("Offered");

		expect(frm.add_custom_button.mock.calls.map(([label]) => label)).toEqual(["Accept", "Decline", "Withdraw", "Change Hours"]);
	});

	it.each(["Accepted", "Declined", "Expired", "Withdrawn"])("has no button once the offer is %s", (status) => {
		const { frm } = refreshed(status);

		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});

	it("has no button on an open offer to a party type other than a contractor", () => {
		const { frm } = refreshed("Offered", "User");

		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});

	it("asks before it withdraws, then withdraws the offer and reads the form again", async () => {
		const { frm, server, confirms } = refreshed("Offered");

		press(frm, "Withdraw");
		expect(confirms[0].message).toBe("Withdraw the offer to Acme Repair? The visit goes on the Needs a Person list.");
		expect(server).not.toHaveBeenCalled();
		await confirms[0].onYes();

		expect(server).toHaveBeenCalledWith("hub_erp.service.contractors.offers.withdraw_by_staff", { offer: "OFFER-1" });
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});

	it("asks for the new hours, starting from the offer's own, then saves them and reads the form again", async () => {
		const { frm, server, prompts } = refreshed("Offered");

		press(frm, "Change Hours");
		expect(prompts[0].field).toMatchObject({ fieldname: "hours", fieldtype: "Float", reqd: 1, default: 1.5 });
		expect(server).not.toHaveBeenCalled();
		await prompts[0].onSubmit({ hours: 3 });

		expect(server).toHaveBeenCalledWith("hub_erp.service.contractors.offers.set_estimate_hours", { offer: "OFFER-1", hours: 3 });
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});
});
