import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeHost, mountWith } from "../../shared/test-support.js";
import App from "./App.vue";

// Desk's `__` fills {0}, {1}; the app asks for it on `globalThis`.
beforeEach(() => {
	globalThis.__ = (text, values = []) => text.replace(/\{(\d+)\}/g, (_match, index) => values[index]);
});
afterEach(() => {
	delete globalThis.__;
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
	machines: {
		total: 3,
		next_start: null,
		rows: [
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
	},
};

const HISTORY = {
	total: 2,
	next_start: null,
	rows: [
		{ when: "2026-10-22", kind: "Issue", doctype: "Issue", name: "ISS-1", status: "Open", detail: "Belt slips", serial_no: "F85-JA-0001" },
		{ when: "2026-07-26", kind: "Installed", doctype: null, name: null, status: null, detail: "Home gym", serial_no: "F85-JA-0001" },
	],
};

// jsdom lays nothing out: every box gets a size, so the lists draw their rows (as the Field Service lists' tests do).
beforeEach(() => {
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(300);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(400);
	vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(100);
});
afterEach(() => {
	vi.restoreAllMocks();
});

function desk(answers = {}, extra = {}) {
	return fakeHost(
		{ get: JANE, history_page: HISTORY, ...answers },
		{
			xcall: vi.fn(async () => ({ doctype: "Warranty Claim", name: "new-warranty-claim-1" })),
			openDraft: vi.fn(),
			newCase: vi.fn(),
			registerSerial: vi.fn(),
			formLink: (doctype, name) => `/desk/${doctype}/${name}`,
			formatDate: (iso) => `d:${iso}`,
			today: "2026-10-22",
			...extra,
		}
	);
}

const show = (host, customer = "Jane Alvarez") => mountWith(App, host, { customer });
const button = (wrapper, label) => wrapper.findAll("button, a").find((element) => element.text() === label);

describe("the Customer 360 summary", () => {
	it("reads the customer it is given and shows who they are, with the counts of Right now", async () => {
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

	it("opens the Register dialog for the customer from Register a serial, and shows the new machine in Machines once it is registered", async () => {
		const host = desk();
		const wrapper = await show(host);
		expect(wrapper.find('[data-machine="T85-JA-0099"]').exists()).toBe(false);

		await button(wrapper, "Register a serial").trigger("click");
		expect(host.registerSerial).toHaveBeenCalledOnce();
		expect(host.registerSerial.mock.calls[0][0]).toBe("Jane Alvarez");

		const registered = { serial_no: "T85-JA-0099", item_code: "T85", item_name: "T85 Treadmill", ...COVERED, case: null, claim: null, rma: null, next: null };
		host.call.mockImplementation(async (method) =>
			method === "get" ? { ...JANE, machines: { ...JANE.machines, total: 4, rows: [registered, ...JANE.machines.rows] } } : HISTORY
		);
		host.registerSerial.mock.calls[0][1]();
		await flushPromises();

		expect(wrapper.get('[data-machine="T85-JA-0099"]').text()).toContain("T85 Treadmill");
		expect(wrapper.text()).toContain("Machines (4)");
	});

	it("has no Call, Email or Open chat for a customer who has no phone, email or chat", async () => {
		const bare = { ...JANE, chat_url: null, customer: { name: "Dana", customer_name: "Dana" } };
		const wrapper = await show(desk({ get: bare }), "Dana");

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
		const host = desk();
		const wrapper = await show(host);

		expect(host.call).toHaveBeenCalledWith("history_page", { customer: "Jane Alvarez", start: 0 });
		const history = wrapper.get('[data-list="history"]');
		expect(history.get('[data-day="2026-10-22"]').text()).toBe("Today");
		expect(history.get('[data-day="2026-07-26"]').text()).toBe("d:2026-07-26");
		const [issue, installed] = history.findAll("[data-event]");
		expect(issue.get("a").attributes("href")).toBe("/desk/Issue/ISS-1");
		expect(installed.text()).toContain("F85-JA-0001 · Home gym");
	});

	it("says so for a customer with no machines and no history", async () => {
		const empty = { ...JANE, machines: { rows: [], total: 0, next_start: null }, orders: [], now: { cases: 0, visits: 0, draft_rmas: 0, orders: 0 } };
		const wrapper = await show(desk({ get: empty, history_page: { rows: [], total: 0, next_start: null } }));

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
});

// A long list is read a page at a time: only the page the server gave is loaded, and the next is asked for when the user
// scrolls to the end of it. The count in the heading is the server's count of all, not the rows loaded so far.
describe("the long lists", () => {
	const machine = (n) => ({ serial_no: `M-${String(n).padStart(4, "0")}`, item_code: "F85", item_name: "F85 Treadmill", ...COVERED, case: null, claim: null, rma: null, next: null });
	const event = (n) => ({ when: "2026-10-22", kind: "Issue", doctype: "Issue", name: `ISS-${n}`, status: "Open", detail: `Case ${n}`, serial_no: null });
	const rowsFrom = (make, start, count) => Array.from({ length: count }, (_, index) => make(start + index));

	const scrollToEnd = async (wrapper, list) => {
		const box = wrapper.get(`[data-list="${list}"]`).element;
		box.scrollTop = 1_000_000;
		box.dispatchEvent(new Event("scroll"));
		await flushPromises();
	};

	it("counts all the machines in the heading while it has only the first page of them", async () => {
		const first = { rows: rowsFrom(machine, 0, 100), total: 4839, next_start: 100 };
		const wrapper = await show(desk({ get: { ...JANE, machines: first } }));

		expect(wrapper.get("h2").text()).toBe("Right now");
		expect(wrapper.text()).toContain("Machines (4839)");
		expect(wrapper.findAll("[data-machine]").length).toBeLessThan(40);
	});

	it("asks for the next page of machines when the user scrolls to the end of the loaded ones, and not before", async () => {
		const pages = { 100: { rows: rowsFrom(machine, 100, 100), total: 250, next_start: 200 }, 200: { rows: rowsFrom(machine, 200, 50), total: 250, next_start: null } };
		const host = desk({ get: { ...JANE, machines: { rows: rowsFrom(machine, 0, 100), total: 250, next_start: 100 } }, machines_page: ({ start }) => pages[start] });
		const wrapper = await show(host);
		expect(host.calls).not.toContain("machines_page");

		await scrollToEnd(wrapper, "machines");
		expect(host.call).toHaveBeenCalledWith("machines_page", { customer: "Jane Alvarez", start: 100 });
		await scrollToEnd(wrapper, "machines");
		expect(host.call).toHaveBeenCalledWith("machines_page", { customer: "Jane Alvarez", start: 200 });

		await scrollToEnd(wrapper, "machines");
		expect(host.calls.filter((call) => call === "machines_page")).toHaveLength(2);
		expect(wrapper.get('[data-machine="M-0249"]').exists()).toBe(true);
	});

	it("says more machines did not load when a page fails, and asks for it again on Try again", async () => {
		let asked = 0;
		const host = desk({
			get: { ...JANE, machines: { rows: rowsFrom(machine, 0, 100), total: 150, next_start: 100 } },
			machines_page: () => {
				asked += 1;
				if (asked === 1) throw new Error("offline");
				return { rows: rowsFrom(machine, 100, 50), total: 150, next_start: null };
			},
		});
		const wrapper = await show(host);

		await scrollToEnd(wrapper, "machines");
		expect(wrapper.text()).toContain("More machines did not load.");

		await button(wrapper, "Try again").trigger("click");
		await flushPromises();
		expect(asked).toBe(2);
		expect(wrapper.text()).not.toContain("More machines did not load.");
	});

	it("shows the rest of the summary while the history is still on its way", async () => {
		let release;
		const host = desk({ history_page: () => new Promise((resolve) => (release = resolve)) });
		const wrapper = await show(host);

		expect(wrapper.text()).toContain("F85 Treadmill");
		expect(wrapper.get("[aria-busy]").exists()).toBe(true);

		release(HISTORY);
		await flushPromises();
		expect(wrapper.find("[aria-busy]").exists()).toBe(false);
		expect(wrapper.text()).toContain("Belt slips");
	});

	it("asks for the next page of history when the user scrolls to the end of the loaded events", async () => {
		const pages = { 0: { rows: rowsFrom(event, 0, 100), total: 130, next_start: 100 }, 100: { rows: rowsFrom(event, 100, 30), total: 130, next_start: null } };
		const host = desk({ history_page: ({ start }) => pages[start] });
		const wrapper = await show(host);
		expect(host.call).toHaveBeenCalledWith("history_page", { customer: "Jane Alvarez", start: 0 });
		expect(host.call).not.toHaveBeenCalledWith("history_page", { customer: "Jane Alvarez", start: 100 });

		await scrollToEnd(wrapper, "history");
		expect(host.call).toHaveBeenCalledWith("history_page", { customer: "Jane Alvarez", start: 100 });
	});

	it("says the history did not load, and reads it again on Try again", async () => {
		let asked = 0;
		const wrapper = await show(
			desk({
				history_page: () => {
					asked += 1;
					if (asked === 1) throw new Error("offline");
					return HISTORY;
				},
			})
		);
		expect(wrapper.text()).toContain("The history did not load.");

		await button(wrapper, "Try again").trigger("click");
		await flushPromises();
		expect(wrapper.text()).toContain("Belt slips");
	});
});
