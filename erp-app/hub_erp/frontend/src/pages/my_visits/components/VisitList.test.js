import { describe, expect, it } from "vitest";

import { fakeHost, mountWith } from "../../../shared/test-support.js";
import { visitOf } from "../test-support.js";
import VisitList from "./VisitList.vue";

const card = (values) => ({
	...visitOf(values),
	service_address: "Jane Alvarez-Shipping",
});

const groups = [
	{ key: "today", label: "Today", visits: [card({ name: "TASK-1" }), card({ name: "TASK-2", customer_name: "Marcus Lee", status: "Working", parts_covered: null, labor_covered: null })] },
	{ key: "later", label: "Later", visits: [card({ name: "TASK-3", exp_start_date: "2026-10-24 08:00:00" })] },
];

describe("My visits", () => {
	it("lists the visits in their groups, each with the customer, address, unit and coverage", async () => {
		const wrapper = await mountWith(VisitList, fakeHost({ my_visits: { groups } }));

		const today = wrapper.get('[data-group="today"]');
		expect(today.text()).toContain("Today (2)");
		expect(today.text()).toContain("Jane Alvarez");
		expect(today.text()).toContain("418 Barton Springs Rd, Austin, TX 78704");
		expect(today.text()).toContain("SOLE F85 Treadmill · F85-JA-0001");
		expect(today.text()).toContain("Parts covered");
		expect(today.text()).toContain("Labor not covered");
		expect(wrapper.get('[data-group="later"]').text()).toContain("Later (1)");
	});

	it("shows a visit that has no claim with no coverage chips", async () => {
		const wrapper = await mountWith(VisitList, fakeHost({ my_visits: { groups } }));

		const marcus = wrapper.findAll("a").find((link) => link.text().includes("Marcus Lee"));
		expect(marcus.text()).not.toMatch(/covered/);
		expect(marcus.text()).toContain("Working");
	});

	it("opens a visit with a tap, and leaves the link to open it in a tab", async () => {
		const host = fakeHost({ my_visits: { groups } });
		const wrapper = await mountWith(VisitList, host);

		const link = wrapper.findAll("a")[1];
		expect(link.attributes("href")).toBe("/desk/my-visits/TASK-2");
		await link.trigger("click");
		expect(host.open).toHaveBeenCalledWith("TASK-2");
	});

	it("says so when no visit is assigned", async () => {
		const wrapper = await mountWith(VisitList, fakeHost({ my_visits: { groups: [] } }));

		expect(wrapper.text()).toContain("No visits are assigned to you.");
		expect(wrapper.findAll("a")).toHaveLength(0);
	});

	it("says the visits did not load, and loads them again on Try again", async () => {
		let attempts = 0;
		const host = fakeHost({
			my_visits: () => {
				attempts += 1;
				if (attempts === 1) throw new Error("offline");
				return { groups };
			},
		});
		const wrapper = await mountWith(VisitList, host);
		expect(wrapper.text()).toContain("The visits did not load.");

		await wrapper.findAll("button").find((button) => button.text() === "Try again").trigger("click");
		await wrapper.vm.$nextTick();
		await new Promise((resolve) => setTimeout(resolve));

		expect(wrapper.text()).toContain("Today (2)");
		expect(wrapper.text()).not.toContain("did not load");
	});
});
