import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeHost, mountWith } from "../../../shared/test-support.js";
import { installTranslation, offerOf, removeTranslation, routerAt } from "../test-support.js";
import OfferList from "./OfferList.vue";

beforeEach(installTranslation);
afterEach(removeTranslation);

const MY_OFFERS = "hub_erp.service.contractors.offer_portal.my_offers";
const ANSWER = "hub_erp.service.contractors.offer_portal.answer_offer";

const button = (wrapper, label) => wrapper.findAll("button").find((candidate) => candidate.text() === label);

// `lists` is what `my_offers` returns each time it is asked; `answer` is what the answer call does.
async function opened({ lists = [[offerOf()]], answer = async () => "Accepted", companies = ["Acme Repair"], company = "" } = {}) {
	const host = fakeHost();
	host.boot = { ...host.boot, is_desk_user: false, is_contractor: true, companies };
	let reads = 0;
	host.request = vi.fn(async (method, args) => {
		if (method === MY_OFFERS) return lists[Math.min(reads++, lists.length - 1)];
		if (method === ANSWER) return answer(args);
		throw new Error(`no answer for ${method}`);
	});
	const router = await routerAt("/?tab=offers");
	const wrapper = await mountWith(OfferList, host, { company }, [router]);
	return { host, router, wrapper };
}

describe("the offers of a contractor", () => {
	it("asks for the offers of every company, or of the one chosen", async () => {
		const all = await opened();
		const one = await opened({ company: "Bolt Service" });

		expect(all.host.request).toHaveBeenCalledWith(MY_OFFERS, { company: undefined });
		expect(one.host.request).toHaveBeenCalledWith(MY_OFFERS, { company: "Bolt Service" });
	});

	it("shows the job as the offer email does, with the estimate and when to answer, and no customer", async () => {
		const { wrapper } = await opened();

		const text = wrapper.get("[data-offer]").text();
		expect(text).toContain("Service visit SER-WRN-1");
		expect(text).toContain("SOLE F85 Treadmill · 78704");
		expect(text).toContain("The belt slips under load.");
		expect(wrapper.get("[data-pay]").text()).toBe("Pay estimate: $142.50 (1.5 h × $95.00)");
		expect(wrapper.get("[data-reply-by]").text()).toBe("Answer by Nov 5, 2026, 9:00 AM");
		expect(wrapper.find("[data-company]").exists()).toBe(false);
	});

	it("names the company for a person who works for more than one", async () => {
		const { wrapper } = await opened({ companies: ["Acme Repair", "Bolt Service"] });

		expect(wrapper.get("[data-company]").text()).toBe("Acme Repair");
	});

	it("says there are no offers", async () => {
		const { wrapper } = await opened({ lists: [[]] });

		expect(wrapper.get("[data-empty]").text()).toBe("No offers.");
	});

	it("says it could not load the offers, and tries again", async () => {
		const host = fakeHost();
		host.boot = { ...host.boot, is_contractor: true, companies: ["Acme Repair"] };
		let reads = 0;
		host.request = vi.fn(async () => {
			if (reads++ === 0) throw new Error("offline");
			return [offerOf()];
		});
		const wrapper = await mountWith(OfferList, host, {}, [await routerAt("/?tab=offers")]);
		expect(wrapper.text()).toContain("The offers did not load.");

		await button(wrapper, "Try again").trigger("click");
		await flushPromises();

		expect(wrapper.find("[data-offer]").exists()).toBe(true);
	});
});

describe("Accept", () => {
	it("asks once more with the day to visit by and the pay estimate, and sends nothing yet", async () => {
		const { host, wrapper } = await opened();

		await button(wrapper, "Accept").trigger("click");

		const confirm = wrapper.get("[data-confirm]").text();
		expect(confirm).toContain("Accept this job? Please visit by Nov 10, 2026.");
		expect(confirm).toContain("Pay estimate: $142.50 (1.5 h × $95.00)");
		expect(host.request).not.toHaveBeenCalledWith(ANSWER, expect.anything(), expect.anything());
	});

	it("goes back to the offer on Cancel, with nothing sent", async () => {
		const { host, wrapper } = await opened();
		await button(wrapper, "Accept").trigger("click");

		await button(wrapper, "Cancel").trigger("click");

		expect(wrapper.find("[data-confirm]").exists()).toBe(false);
		expect(button(wrapper, "Accept")).toBeDefined();
		expect(host.request).not.toHaveBeenCalledWith(ANSWER, expect.anything(), expect.anything());
	});

	it("sends the Accept when the person confirms, then opens the job to pick the day", async () => {
		const { host, router, wrapper } = await opened();
		await button(wrapper, "Accept").trigger("click");

		await button(wrapper, "Yes, accept the job").trigger("click");
		await flushPromises();

		expect(host.request).toHaveBeenCalledWith(ANSWER, { offer: "OFFER-1", accepted: 1 }, { silent: true });
		expect(router.currentRoute.value.name).toBe("job");
		expect(router.currentRoute.value.params.job).toBe("TASK-1");
	});

	it("shows the server's sentence when the Accept was refused for no price, and reads the offers again", async () => {
		const noPrice = "This job cannot be accepted online. Please call the office.";
		const refused = vi.fn(async () => {
			throw { exc_type: "CannotAcceptOnline", _server_messages: JSON.stringify([JSON.stringify({ message: noPrice })]) };
		});
		const { host, wrapper } = await opened({ answer: refused, lists: [[offerOf()], []] });
		await button(wrapper, "Accept").trigger("click");

		await button(wrapper, "Yes, accept the job").trigger("click");
		await flushPromises();

		expect(host.request).toHaveBeenCalledWith(ANSWER, { offer: "OFFER-1", accepted: 1 }, { silent: true });
		expect(wrapper.get("[data-refused]").text()).toBe(noPrice);
		expect(wrapper.find("[data-offer]").exists()).toBe(false);
		expect(host.request.mock.calls.filter(([method]) => method === MY_OFFERS)).toHaveLength(2);
	});

	it("shows the server's own sentence for any other refusal", async () => {
		const closed = "OFFER-1 was already answered.";
		const refused = vi.fn(async () => {
			throw { exc_type: "ValidationError", _server_messages: JSON.stringify([JSON.stringify({ message: closed })]) };
		});
		const { wrapper } = await opened({ answer: refused, lists: [[offerOf()], []] });
		await button(wrapper, "Accept").trigger("click");

		await button(wrapper, "Yes, accept the job").trigger("click");
		await flushPromises();

		expect(wrapper.get("[data-refused]").text()).toBe(closed);
	});

	it("says the offer was not accepted when the server gave no sentence, and reads the offers again", async () => {
		const refused = vi.fn(async () => {
			throw new Error("closed");
		});
		const { host, router, wrapper } = await opened({ answer: refused, lists: [[offerOf()], []] });
		await button(wrapper, "Accept").trigger("click");

		await button(wrapper, "Yes, accept the job").trigger("click");
		await flushPromises();

		expect(wrapper.get("[data-refused]").text()).toContain("The answer was not accepted.");
		expect(wrapper.find("[data-offer]").exists()).toBe(false);
		expect(host.request.mock.calls.filter(([method]) => method === MY_OFFERS)).toHaveLength(2);
		expect(router.currentRoute.value.name).toBe("jobs");
	});
});

describe("Decline", () => {
	it("offers the five reasons and a named note box, and sends nothing yet", async () => {
		const { host, wrapper } = await opened();

		await button(wrapper, "Decline").trigger("click");

		const options = wrapper.get("[data-reason]").findAll("option").map((option) => option.text());
		expect(options).toEqual(["Why not? (optional)", "Too far", "Too busy", "No skill", "Price", "Other"]);
		// A screen reader reads a placeholder as no name, so the note box carries its own.
		expect(wrapper.get("[data-note] textarea, textarea[data-note]").attributes("aria-label")).toBe("A note for the office (optional)");
		expect(host.request).not.toHaveBeenCalledWith(ANSWER, expect.anything(), expect.anything());
	});

	it("sends the reason and the note, then reads the offers again so the answered one leaves the tab", async () => {
		const { host, wrapper } = await opened({ lists: [[offerOf()], []] });
		await button(wrapper, "Decline").trigger("click");
		await wrapper.get("[data-reason]").setValue("Too far");
		await wrapper.get("[data-note] textarea, textarea[data-note]").setValue("An hour away");

		await button(wrapper, "Decline the job").trigger("click");
		await flushPromises();

		expect(host.request).toHaveBeenCalledWith(ANSWER, { offer: "OFFER-1", accepted: 0, reason: "Too far", note: "An hour away" }, { silent: true });
		expect(wrapper.find("[data-offer]").exists()).toBe(false);
		expect(wrapper.get("[data-empty]").text()).toBe("No offers.");
	});

	it("may be sent with no reason and no note", async () => {
		const { host, wrapper } = await opened({ lists: [[offerOf()], []] });
		await button(wrapper, "Decline").trigger("click");

		await button(wrapper, "Decline the job").trigger("click");
		await flushPromises();

		expect(host.request).toHaveBeenCalledWith(ANSWER, { offer: "OFFER-1", accepted: 0, reason: undefined, note: undefined }, { silent: true });
	});
});
