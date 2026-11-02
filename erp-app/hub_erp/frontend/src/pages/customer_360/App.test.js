import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeHost, mountWith } from "../../shared/test-support.js";
import App from "./App.vue";
import { PAUSE_MS } from "./lib/search.js";

// Desk's `__` fills {0}, {1}; the app asks for it on `globalThis`.
beforeEach(() => {
	globalThis.__ = (text, values = []) => text.replace(/\{(\d+)\}/g, (_match, index) => values[index]);
});
afterEach(() => {
	delete globalThis.__;
	vi.useRealTimers();
});

const COVERED = {
	components: [
		{ component: "Frame", covered: 1, covered_until: "2028-07-22", lifetime: 0 },
		{ component: "Battery", covered: 1, covered_until: "2027-07-23", lifetime: 0 },
	],
};
const ENDED = { components: [{ component: "Frame", covered: 0, covered_until: "2026-01-01", lifetime: 0 }] };

const JANE = {
	customer: {
		name: "Jane Alvarez",
		customer_name: "Jane Alvarez",
		phone: "+1 512 555 0142",
		email: "jane.alvarez@example.com",
		address: "418 Barton Springs Rd, Austin, TX 78704",
	},
	chat_url: "https://chat.example.com/c/42",
	hidden: [],
	now: { cases: 1, visits: 0, draft_rmas: 1, orders: 2 },
	orders: [{ name: "SAL-ORD-2026-00001", status: "To Deliver and Bill" }],
	machines: [
		{
			serial_no: "F85-JA-0001",
			item_code: "F85",
			item_name: "F85 Treadmill",
			...COVERED,
			case: { name: "ISS-1" },
			claim: null,
			rma: null,
			next: { action: "make_claim", issue: "ISS-1" },
		},
		{
			serial_no: "E35-JA-0007",
			item_code: "E35",
			item_name: "E35 Elliptical",
			...ENDED,
			case: null,
			claim: null,
			rma: { name: "RMA-1" },
			next: null,
		},
		{ serial_no: "TT8-JA-0003", item_code: "TT8", item_name: "TT8", ...ENDED, case: null, claim: null, rma: null, next: { action: "start_rma" } },
	],
	history: [
		{ when: "2026-10-22", kind: "Issue", doctype: "Issue", name: "ISS-1", status: "Open", detail: "Belt slips", serial_no: "F85-JA-0001" },
		{ when: "2026-07-26", kind: "Installed", doctype: null, name: null, status: null, detail: "Home gym", serial_no: "F85-JA-0001" },
	],
};

function desk(answers = {}, extra = {}) {
	return fakeHost(
		{ get: JANE, ...answers },
		{
			xcall: vi.fn(async () => ({ doctype: "Warranty Claim", name: "new-warranty-claim-1" })),
			openDraft: vi.fn(),
			newCase: vi.fn(),
			formLink: (doctype, name) => `/desk/${doctype}/${name}`,
			formatDate: (iso) => `d:${iso}`,
			today: "2026-10-22",
			...extra,
		}
	);
}

const show = (host, route = ["Jane Alvarez", 1]) => mountWith(App, host, { route });
const button = (wrapper, label) => wrapper.findAll("button, a").find((element) => element.text() === label);

describe("the page", () => {
	it("reads the customer of the route and shows who they are, with the counts of Right now", async () => {
		const host = desk();
		const wrapper = await show(host);

		expect(host.call).toHaveBeenCalledWith("get", { customer: "Jane Alvarez" });
		expect(wrapper.text()).toContain("Jane Alvarez");
		expect(wrapper.text()).toContain("+1 512 555 0142");
		expect(wrapper.text()).toContain("418 Barton Springs Rd, Austin, TX 78704");
		const counts = Object.fromEntries(["cases", "visits", "draft_rmas", "orders"].map((key) => [key, wrapper.get(`[data-row="${key}"]`).text()]));
		expect(counts).toEqual({ cases: "Open cases1", visits: "Visits booked0", draft_rmas: "Draft RMAs1", orders: "Open orders2" });
		expect(wrapper.text()).toContain("SAL-ORD-2026-00001");
	});

	it("reaches the customer by phone, email and chat, and starts a case", async () => {
		const host = desk();
		const wrapper = await show(host);

		await button(wrapper, "Call").trigger("click");
		await button(wrapper, "Email").trigger("click");
		expect(host.go.mock.calls).toEqual([["tel:+15125550142"], ["mailto:jane.alvarez@example.com"]]);
		expect(button(wrapper, "Open chat").attributes("href")).toBe("https://chat.example.com/c/42");
		await button(wrapper, "New case").trigger("click");
		expect(host.newCase).toHaveBeenCalledWith("Jane Alvarez");
	});

	it("has no Call, Email or Open chat for a customer who has no phone, email or chat", async () => {
		const bare = { ...JANE, chat_url: null, customer: { name: "Dana", customer_name: "Dana" } };
		const wrapper = await show(desk({ get: bare }), ["Dana", 1]);

		expect(["Call", "Email", "Open chat"].map((label) => button(wrapper, label))).toEqual([undefined, undefined, undefined]);
		expect(wrapper.text()).toContain("No phone, email or address on the customer.");
		expect(button(wrapper, "New case")).toBeDefined();
	});

	it("shows each machine with its coverage and its open work, and the one step it can take", async () => {
		const wrapper = await show(desk());

		const f85 = wrapper.get('[data-machine="F85-JA-0001"]');
		expect(f85.text()).toContain("F85 Treadmill");
		expect(f85.text()).toContain("Covered");
		expect(f85.text()).toContain("Case ISS-1");
		expect(f85.text()).toContain("Make claim");
		const e35 = wrapper.get('[data-machine="E35-JA-0007"]');
		expect(e35.text()).toContain("Out of warranty");
		expect(e35.text()).toContain("RMA RMA-1");
		expect(e35.text()).not.toMatch(/Make claim|Start RMA/);
		expect(wrapper.get('[data-machine="TT8-JA-0003"]').text()).toContain("Start RMA");
	});

	it("starts a case on one machine, with the customer and that serial", async () => {
		const host = desk();
		const wrapper = await show(host);

		await button(wrapper.get('[data-machine="F85-JA-0001"]'), "New case on this serial").trigger("click");
		expect(host.newCase).toHaveBeenCalledWith("Jane Alvarez", "F85-JA-0001");
	});

	it("opens the draft that Make claim asks for, and nothing is saved", async () => {
		const host = desk();
		const wrapper = await show(host);

		await button(wrapper.get('[data-machine="F85-JA-0001"]'), "Make claim").trigger("click");
		await flushPromises();

		expect(host.xcall).toHaveBeenCalledWith("hub_erp.service.claims.make_warranty_claim", { source_name: "ISS-1" });
		expect(host.openDraft).toHaveBeenCalledWith({ doctype: "Warranty Claim", name: "new-warranty-claim-1" });
	});

	it("asks for an RMA of the unit with Start RMA", async () => {
		const host = desk();
		const wrapper = await show(host);

		await button(wrapper.get('[data-machine="TT8-JA-0003"]'), "Start RMA").trigger("click");
		await flushPromises();

		expect(host.xcall).toHaveBeenCalledWith("hub_erp.service.rma.actions.make_rma", { source_doctype: "Serial No", source_name: "TT8-JA-0003" });
	});

	it("shows the history by day, with Today for today, and links a line to its document", async () => {
		const wrapper = await show(desk());

		expect(wrapper.get('[data-day="2026-10-22"]').text()).toContain("Today");
		expect(wrapper.get('[data-day="2026-10-22"] a').attributes("href")).toBe("/desk/Issue/ISS-1");
		expect(wrapper.get('[data-day="2026-07-26"]').text()).toContain("d:2026-07-26");
		expect(wrapper.get('[data-day="2026-07-26"]').text()).toContain("F85-JA-0001 · Home gym");
	});

	it("says so for a customer with no machines and no history", async () => {
		const empty = { ...JANE, machines: [], history: [], orders: [], now: { cases: 0, visits: 0, draft_rmas: 0, orders: 0 } };
		const wrapper = await show(desk({ get: empty }));

		expect(wrapper.text()).toContain("No machines.");
		expect(wrapper.text()).toContain("Nothing has happened yet.");
	});

	it("names what the person's roles cannot read, so a zero is not taken for a count", async () => {
		const wrapper = await show(desk({ get: { ...JANE, hidden: ["Issue", "Task"] } }));

		expect(wrapper.text()).toContain("Not shown, because your roles cannot read it: Issue, Task.");
	});

	it("says the customer could not be shown, and reads them again on Try again", async () => {
		let attempts = 0;
		const host = desk({
			get: () => {
				attempts += 1;
				if (attempts === 1) throw new Error("denied");
				return JANE;
			},
		});
		const wrapper = await show(host);
		expect(wrapper.text()).toContain("This customer could not be shown.");

		await button(wrapper, "Try again").trigger("click");
		await flushPromises();

		expect(wrapper.text()).toContain("F85 Treadmill");
		expect(wrapper.text()).not.toContain("could not be shown");
	});

	it("reads nothing, and asks for a search, when the route names no customer", async () => {
		const host = desk();
		const wrapper = await show(host, []);

		expect(host.calls).toEqual([]);
		expect(wrapper.text()).toContain("Search for a customer");
	});
});

describe("the search box", () => {
	const ROWS = [
		{ customer: "Jane Alvarez", customer_name: "Jane Alvarez", kind: "Customer", match: "+1 512 555 0142 · jane.alvarez@example.com" },
		{ customer: "Peak Fitness Gym", customer_name: "Peak Fitness Gym", kind: "Serial No", match: "F85-PK-0001" },
	];

	async function type(wrapper, text) {
		const input = wrapper.get("input");
		await input.setValue(text);
		await vi.advanceTimersByTimeAsync(PAUSE_MS);
		await flushPromises();
	}

	it("asks the server after a pause and lists the customers, each with what matched", async () => {
		vi.useFakeTimers();
		const host = desk({ find: ROWS });
		const wrapper = await show(host, []);

		await type(wrapper, "5125550142");

		expect(host.call).toHaveBeenCalledWith("find", { query: "5125550142" });
		const options = wrapper.findAll('[role="option"]');
		expect(options).toHaveLength(2);
		expect(options[1].text()).toContain("Serial No · F85-PK-0001");
	});

	it("goes to the customer that was picked and clears the box", async () => {
		vi.useFakeTimers();
		const host = desk({ find: ROWS });
		const wrapper = await show(host, []);
		await type(wrapper, "jane");

		await wrapper.get('[role="option"] button').trigger("click");

		expect(host.open).toHaveBeenCalledWith("Jane Alvarez");
		expect(wrapper.get("input").element.value).toBe("");
		expect(wrapper.find('[role="listbox"]').exists()).toBe(false);
	});

	it("keeps the rows when a press on a row blurs the box, so the first click goes to the customer", async () => {
		vi.useFakeTimers();
		const host = desk({ find: ROWS });
		const wrapper = await show(host, []);
		await type(wrapper, "jane");

		// A press on a row blurs the input first: the browser fires `change` with the same text, before the click.
		await wrapper.get("input").trigger("change");

		expect(wrapper.text()).not.toContain("Searching...");
		await wrapper.get('[role="option"] button').trigger("click");
		expect(host.open).toHaveBeenCalledWith("Jane Alvarez");
	});

	it("says no customer was found, and does not ask for one letter", async () => {
		vi.useFakeTimers();
		const host = desk({ find: [] });
		const wrapper = await show(host, []);

		await type(wrapper, "j");
		expect(host.calls).toEqual([]);

		await type(wrapper, "zzzz");
		expect(wrapper.text()).toContain("No customer found");
	});
});
