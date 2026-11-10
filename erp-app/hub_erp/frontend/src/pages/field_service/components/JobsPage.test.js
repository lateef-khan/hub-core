import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { HOST } from "../../../shared/host.js";
import { fakeHost } from "../../../shared/test-support.js";
import { routerAt } from "../test-support.js";
import JobsPage from "./JobsPage.vue";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

async function page(path = "/", { companies } = {}) {
	const host = fakeHost(
		{ my_visits: { groups: [] }, done_visits: { visits: [], has_more: false } },
		companies ? { boot: { companies, is_contractor: true } } : {},
	);
	const router = await routerAt(path);
	const wrapper = mount(JobsPage, { global: { plugins: [router], provide: { [HOST]: host } } });
	await vi.runOnlyPendingTimersAsync();
	await flushPromises();
	return { host, router, wrapper };
}

describe("the job list screen", () => {
	it("searches after the person stops typing, and keeps the search in the address", async () => {
		const { host, router, wrapper } = await page();

		await wrapper.get("input").setValue("alvarez");
		expect(host.call).not.toHaveBeenCalledWith("my_visits", { search: "alvarez" });
		await vi.advanceTimersByTimeAsync(300);
		await flushPromises();

		expect(router.currentRoute.value.query.q).toBe("alvarez");
		expect(host.call).toHaveBeenLastCalledWith("my_visits", { search: "alvarez" });
	});

	it("opens with the search that is in the address", async () => {
		const { host, wrapper } = await page("/?q=F85-JA-0001");

		expect(wrapper.get("input").element.value).toBe("F85-JA-0001");
		expect(host.call).toHaveBeenCalledWith("my_visits", { search: "F85-JA-0001" });
	});

	it("has the five day tabs as a row, and opens Done from one", async () => {
		const { router, wrapper } = await page();
		const tabs = wrapper.findAll("[data-day-tabs] button[role=radio]").map((tab) => tab.text());
		expect(tabs).toEqual(["Today", "Earlier", "Later", "No day planned", "Done"]);

		await wrapper.findAll("[data-day-tabs] button[role=radio]")[4].trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.query.tab).toBe("done");
		expect(wrapper.text()).toContain("No finished jobs.");
	});

	it("opens Today for a tab the address does not know", async () => {
		const { wrapper } = await page("/?tab=sometime");

		const checked = wrapper.findAll("[data-day-tabs] button[role=radio]").filter((tab) => tab.attributes("aria-checked") === "true");
		expect(checked.map((tab) => tab.text())).toEqual(["Today"]);
	});
});

describe("the Offers tab", () => {
	it("is the first tab of a contractor user and no one else's", async () => {
		const technician = await page("/");
		const contractor = await page("/", { companies: ["Acme Repair"] });

		const labels = (wrapper) => wrapper.findAll("[data-day-tabs] button[role=radio]").map((tab) => tab.text());
		expect(labels(technician.wrapper)).not.toContain("Offers");
		expect(labels(contractor.wrapper)).toEqual(["Offers", "Today", "Earlier", "Later", "No day planned", "Done"]);
	});

	it("shows the offers in place of the jobs and the search, and keeps the tab in the address", async () => {
		const { host, router, wrapper } = await page("/", { companies: ["Acme Repair"] });
		host.request.mockResolvedValue([]);

		await wrapper.findAll("[data-day-tabs] button[role=radio]")[0].trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.query.tab).toBe("offers");
		expect(host.request).toHaveBeenCalledWith("hub_erp.service.contractors.offer_portal.my_offers", { company: undefined });
		expect(wrapper.text()).toContain("No offers.");
		expect(wrapper.find("input[type=search]").exists()).toBe(false);
	});

	it("opens Today for a technician whose address says offers", async () => {
		const { wrapper } = await page("/?tab=offers");

		const checked = wrapper.findAll("[data-day-tabs] button[role=radio]").filter((tab) => tab.attributes("aria-checked") === "true");
		expect(checked.map((tab) => tab.text())).toEqual(["Today"]);
	});
});

describe("the company filter of a contractor user", () => {
	const companies = ["Acme Repair", "Bolt Service"];

	it("is not there for a person who works for one company, or for a technician", async () => {
		expect((await page("/")).wrapper.find("[data-company-filter]").exists()).toBe(false);
		expect((await page("/", { companies: ["Acme Repair"] })).wrapper.find("[data-company-filter]").exists()).toBe(false);
	});

	it("lists every company, starts on all of them, and puts the choice in the address", async () => {
		const { host, router, wrapper } = await page("/", { companies });
		const filter = wrapper.get("[data-company-filter]");
		expect(filter.findAll("option").map((option) => option.text())).toEqual(["All companies", "Acme Repair", "Bolt Service"]);
		expect(host.call).toHaveBeenCalledWith("my_visits", { search: undefined, company: undefined });

		await filter.setValue("Bolt Service");
		await flushPromises();

		expect(router.currentRoute.value.query.company).toBe("Bolt Service");
		expect(host.call).toHaveBeenLastCalledWith("my_visits", { search: undefined, company: "Bolt Service" });
	});

	it("opens on the company in the address, and ignores a company that is not the person's", async () => {
		const chosen = await page("/?company=Bolt+Service", { companies });
		const other = await page("/?company=Rival+Repair", { companies });

		expect(chosen.wrapper.get("[data-company-filter]").element.value).toBe("Bolt Service");
		expect(chosen.host.call).toHaveBeenCalledWith("my_visits", { search: undefined, company: "Bolt Service" });
		expect(other.host.call).toHaveBeenCalledWith("my_visits", { search: undefined, company: undefined });
	});
});

// The map is the shared one (its own test: src/desk/map_panel.test.js); here a stand-in shows what the page gives it.
const MapStandIn = {
	name: "MapPanel",
	props: { points: { type: Array, required: true } },
	emits: ["pick"],
	template: `<div data-map><button v-for="point in points" :key="point.id" :data-pin="point.id" @click="$emit('pick', point.id)">{{ point.label }}</button></div>`,
};

// Two of Today's jobs, one at a place the map knows (the lab's Ohio Stadium) and one whose Address has no point.
const TODAY = {
	groups: [
		{
			key: "today",
			label: "Today",
			visits: [
				{ name: "TASK-1", subject: "Service visit SER-WRN-1", label: "Jane Alvarez", lat: 40.0016458, lng: -83.0197374 },
				{ name: "TASK-2", subject: "Service visit SER-WRN-2", label: "Sam Lee", lat: null, lng: null },
			],
		},
	],
};

async function mapPage(path, visits = TODAY) {
	const host = fakeHost({ my_visits: visits, done_visits: { visits: [], has_more: false } });
	const router = await routerAt(path);
	const wrapper = mount(JobsPage, { global: { plugins: [router], provide: { [HOST]: host }, stubs: { MapPanel: MapStandIn } } });
	await vi.runOnlyPendingTimersAsync();
	await flushPromises();
	return { router, wrapper };
}

describe("the map of the jobs", () => {
	it("shows the tab's jobs on the map when Map is picked, and keeps it in the address", async () => {
		const { router, wrapper } = await mapPage("/");

		await wrapper.get("[data-view-switch] button:last-child").trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.query.view).toBe("map");
		expect(wrapper.findAll("[data-pin]").map((pin) => pin.text())).toEqual(["Jane Alvarez"]);
	});

	it("opens a job from its pin", async () => {
		const { router, wrapper } = await mapPage("/?view=map");

		await wrapper.get("[data-pin=TASK-1]").trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.name).toBe("job");
		expect(router.currentRoute.value.params.job).toBe("TASK-1");
	});

	it("says so when no job of the tab has a place on the map", async () => {
		const unplaced = { groups: [{ ...TODAY.groups[0], visits: [TODAY.groups[0].visits[1]] }] };

		const { wrapper } = await mapPage("/?view=map", unplaced);

		expect(wrapper.find("[data-map]").exists()).toBe(false);
		expect(wrapper.get("[data-no-map]").text()).toBe("No job here has a place on the map.");
	});
});
