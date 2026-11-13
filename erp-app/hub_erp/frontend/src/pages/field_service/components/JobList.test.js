import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeHost, mountWith } from "../../../shared/test-support.js";
import { routerAt, visitOf } from "../test-support.js";
import JobList from "./JobList.vue";

const card = (values) => ({
	...visitOf(values),
	service_address: "Jane Alvarez-Shipping",
});

const groups = [
	{ key: "today", label: "Today", visits: [card({ name: "TASK-1" }), card({ name: "TASK-2", customer_name: "Marcus Lee", status: "Working", components: null })] },
	{ key: "later", label: "Later", visits: [card({ name: "TASK-3", exp_start_date: "2026-10-24 08:00:00" })] },
];

const finished = (count, from = 0) =>
	Array.from({ length: count }, (_, index) => card({ name: `DONE-${from + index}`, customer_name: `Customer ${from + index}`, status: "Completed", completion_status: "Fully Completed", is_done: true }));

async function listed(props, answers, extra) {
	const host = fakeHost(answers, extra);
	const router = await routerAt("/");
	const wrapper = await mountWith(JobList, host, props, [router]);
	return { host, router, wrapper };
}

// jsdom lays nothing out: the page's scroll box gets a size, so the Done list draws its cards.
beforeEach(() => {
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(800);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(400);
});

afterEach(() => {
	vi.restoreAllMocks();
});

describe("the open jobs", () => {
	it("lists the jobs of the tab, each with the customer, address, unit and coverage", async () => {
		const { wrapper } = await listed({ tab: "today" }, { my_visits: { groups } });

		const today = wrapper.get('[data-tab="today"]');
		expect(today.findAll("li")).toHaveLength(2);
		expect(today.text()).toContain("Jane Alvarez");
		expect(today.text()).toContain("418 Barton Springs Rd, Austin, TX 78704");
		expect(today.text()).toContain("SOLE F85 Treadmill · F85-JA-0001");
		expect(today.text()).toContain("Frame covered");
		expect(today.text()).toContain("Motor not covered");
		expect(wrapper.text()).not.toContain("8:00 AM");
	});

	it("shows another tab's group, with the day in front of the time", async () => {
		const { wrapper } = await listed({ tab: "later" }, { my_visits: { groups } });

		expect(wrapper.get('[data-tab="later"]').findAll("li")).toHaveLength(1);
		expect(wrapper.text()).toContain("Sat, Oct 24, 8:00 AM");
	});

	it("shows a job that has no claim with no coverage chips", async () => {
		const { wrapper } = await listed({ tab: "today" }, { my_visits: { groups } });

		const marcus = wrapper.findAll("a").find((link) => link.text().includes("Marcus Lee"));
		expect(marcus.text()).not.toMatch(/covered/);
		expect(marcus.text()).toContain("Working");
	});

	it("links each job to its own address, so a long press opens it in a tab", async () => {
		const { wrapper } = await listed({ tab: "today" }, { my_visits: { groups } });

		expect(wrapper.findAll("a")[1].attributes("href")).toBe("/field-service/TASK-2");
	});

	it("says there are no jobs in a tab with none", async () => {
		const { wrapper } = await listed({ tab: "earlier" }, { my_visits: { groups } });

		expect(wrapper.get("[data-empty]").text()).toBe("No jobs.");
		expect(wrapper.findAll("a")).toHaveLength(0);
	});

	it("asks for the search the page has typed, and reads again when it changes", async () => {
		const { host, wrapper } = await listed({ tab: "today", search: "alvarez" }, { my_visits: { groups } });
		expect(host.call).toHaveBeenLastCalledWith("my_visits", { search: "alvarez" });

		await wrapper.setProps({ search: "F85" });
		await flushPromises();

		expect(host.call).toHaveBeenLastCalledWith("my_visits", { search: "F85" });
	});

	it("shows only the jobs of the newest search when an older answer comes back last", async () => {
		const waiting = {};
		const my_visits = ({ search }) => new Promise((resolve) => (waiting[search ?? ""] = resolve));
		const { wrapper } = await listed({ tab: "today" }, { my_visits });
		waiting[""]({ groups: [] });

		await wrapper.setProps({ search: "F8" });
		await wrapper.setProps({ search: "F85" });
		waiting.F85({ groups: [{ key: "today", label: "Today", visits: [card({ name: "TASK-85" })] }] });
		await flushPromises();
		waiting.F8({ groups });
		await flushPromises();

		expect(wrapper.findAll("li")).toHaveLength(1);
		expect(wrapper.get("a").attributes("href")).toBe("/field-service/TASK-85");
	});

	it("says the jobs did not load, and loads them again on Try again", async () => {
		let attempts = 0;
		const { wrapper } = await listed(
			{ tab: "today" },
			{
				my_visits: () => {
					attempts += 1;
					if (attempts === 1) throw new Error("offline");
					return { groups };
				},
			},
		);
		expect(wrapper.text()).toContain("The jobs did not load.");

		await wrapper.findAll("button").find((button) => button.text() === "Try again").trigger("click");
		await flushPromises();

		expect(wrapper.findAll("li")).toHaveLength(2);
	});
});

describe("the finished jobs", () => {
	it("reads them only when the Done tab is shown, newest first as the server gives them, with how each ended", async () => {
		const done = vi.fn(() => ({ visits: finished(2), has_more: false }));
		const { host, wrapper } = await listed({ tab: "today" }, { my_visits: { groups }, done_visits: done });
		expect(done).not.toHaveBeenCalled();

		await wrapper.setProps({ tab: "done" });
		await flushPromises();

		expect(host.call).toHaveBeenLastCalledWith("done_visits", { search: undefined, start: 0 });
		const rows = wrapper.get('[data-tab="done"]').findAll("li");
		expect(rows.map((row) => row.text().match(/Customer \d/)[0])).toEqual(["Customer 0", "Customer 1"]);
		expect(rows[0].text()).toContain("Fully Completed");
	});

	it("says a job the office has not reviewed yet is waiting for review, not how it ended", async () => {
		const waiting = { ...finished(1)[0], status: "Pending Review" };
		const { wrapper } = await listed({ tab: "done" }, { my_visits: { groups: [] }, done_visits: { visits: [waiting], has_more: false } });

		const row = wrapper.get('[data-tab="done"] li').text();
		expect(row).toContain("Waiting for review");
		expect(row).not.toContain("Fully Completed");
	});

	it("says there are no finished jobs", async () => {
		const { wrapper } = await listed({ tab: "done" }, { my_visits: { groups: [] }, done_visits: { visits: [], has_more: false } });

		expect(wrapper.get("[data-empty]").text()).toBe("No finished jobs.");
	});

	it("loads the next page when the end of the list is on screen, and stops at the last page", async () => {
		const pages = [{ visits: finished(2), has_more: true }, { visits: finished(1, 2), has_more: false }];
		const { host, wrapper } = await listed({ tab: "done" }, { my_visits: { groups: [] }, done_visits: () => pages.shift() });
		await flushPromises();

		expect(host.call).toHaveBeenCalledWith("done_visits", { search: undefined, start: 2 });
		expect(wrapper.findAll("li")).toHaveLength(3);
		expect(host.call.mock.calls.filter(([method]) => method === "done_visits")).toHaveLength(2);
	});

	it("draws only the cards on screen of a long list, and keeps the place of the rest", async () => {
		vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(120);
		const { wrapper } = await listed({ tab: "done" }, { my_visits: { groups: [] }, done_visits: { visits: finished(300), has_more: true } });
		await flushPromises();

		const drawn = wrapper.get('[data-tab="done"]').findAll("li").length;
		expect(drawn).toBeGreaterThan(0);
		expect(drawn).toBeLessThan(40);
		expect(wrapper.get('[data-tab="done"]').attributes("style")).toMatch(/height: \d{4,}px/);
	});

	it("waits for Try again after a page did not load, while the end of the list stays on screen", async () => {
		let pageCalls = 0;
		const done = () => {
			pageCalls += 1;
			if (pageCalls === 1) return { visits: finished(2), has_more: true };
			if (pageCalls === 2) throw new Error("offline");
			return { visits: finished(1, 2), has_more: false };
		};
		const { wrapper } = await listed({ tab: "done" }, { my_visits: { groups: [] }, done_visits: done });
		await flushPromises();
		await flushPromises();

		expect(pageCalls).toBe(2);
		expect(wrapper.text()).toContain("More jobs did not load.");

		await wrapper.findAll("button").find((button) => button.text() === "Try again").trigger("click");
		await flushPromises();

		expect(pageCalls).toBe(3);
		expect(wrapper.findAll("li")).toHaveLength(3);
		expect(wrapper.text()).not.toContain("More jobs did not load.");
	});

	it("starts again from the first page for a new search", async () => {
		const { host, wrapper } = await listed({ tab: "done", search: "" }, { my_visits: { groups: [] }, done_visits: { visits: finished(1), has_more: false } });

		await wrapper.setProps({ search: "F85" });
		await flushPromises();

		expect(host.call).toHaveBeenLastCalledWith("done_visits", { search: "F85", start: 0 });
	});
});

describe("a contractor user's list", () => {
	const contractorCard = (values) => ({ ...card(values), company: "Acme Repair", ...values });
	const contractor = (companies) => ({ boot: { companies, is_contractor: true } });
	const open = [{ key: "today", label: "Today", visits: [contractorCard({ name: "TASK-1" }), contractorCard({ name: "TASK-2", company: "Bolt Service" })] }];

	it("names the company on each card when the person works for more than one", async () => {
		const { wrapper } = await listed({ tab: "today" }, { my_visits: { groups: open } }, contractor(["Acme Repair", "Bolt Service"]));

		const names = wrapper.findAll("[data-company]").map((company) => company.text());
		expect(names).toEqual(["Acme Repair", "Bolt Service"]);
	});

	it("names no company for a person who works for one", async () => {
		const { wrapper } = await listed({ tab: "today" }, { my_visits: { groups: open } }, contractor(["Acme Repair"]));

		expect(wrapper.find("[data-company]").exists()).toBe(false);
	});

	it("reads the lists for the company chosen", async () => {
		const { host } = await listed({ tab: "done", company: "Bolt Service" }, { my_visits: { groups: [] }, done_visits: { visits: [], has_more: false } }, contractor(["Acme Repair", "Bolt Service"]));

		expect(host.call).toHaveBeenCalledWith("my_visits", { search: undefined, company: "Bolt Service" });
		expect(host.call).toHaveBeenCalledWith("done_visits", { search: undefined, company: "Bolt Service", start: 0 });
	});

	it("shows a finished job by its title, with its number and the day, and a cancelled one in red", async () => {
		const done = [
			contractorCard({ name: "TASK-7", subject: "Service visit WC-7", customer_name: null, address: null, status: "Completed", completion_status: "Fully Completed", completed_on: "2026-10-21" }),
			contractorCard({ name: "TASK-8", subject: "Service visit WC-8", customer_name: null, address: null, status: "Cancelled", completion_status: null, completed_on: null }),
		];
		const { wrapper } = await listed({ tab: "done" }, { my_visits: { groups: [] }, done_visits: { visits: done, has_more: false } }, contractor(["Acme Repair"]));

		const [finishedCard, cancelledCard] = wrapper.findAll("li");
		expect(finishedCard.text()).toContain("Service visit WC-7");
		expect(finishedCard.get("[data-finished]").text()).toMatch(/^TASK-7 · Oct 21, 2026$/);
		expect(finishedCard.text()).toContain("Fully Completed");
		expect(cancelledCard.text()).toContain("Cancelled");
		expect(cancelledCard.get("[data-finished]").text()).toBe("TASK-8");
	});

	it("reads the finished list again for a new company", async () => {
		const { host, wrapper } = await listed({ tab: "done", company: "" }, { my_visits: { groups: [] }, done_visits: { visits: [], has_more: false } }, contractor(["Acme Repair", "Bolt Service"]));

		await wrapper.setProps({ company: "Acme Repair" });
		await flushPromises();

		expect(host.call).toHaveBeenLastCalledWith("done_visits", { search: undefined, company: "Acme Repair", start: 0 });
	});
});

describe("a job taken away from a technician", () => {
	it("is in Done as Cancelled, with its title and no customer", async () => {
		const taken = [card({ name: "TASK-9", subject: "Service visit WC-9", customer_name: null, address: null, serial_no: null, status: "Cancelled", completion_status: null, components: null })];
		const { wrapper } = await listed({ tab: "done" }, { my_visits: { groups: [] }, done_visits: { visits: taken, has_more: false } });

		const text = wrapper.get("li").text();
		expect(text).toContain("Service visit WC-9");
		expect(text).toContain("Cancelled");
		expect(text).not.toContain("Jane Alvarez");
	});
});
