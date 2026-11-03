import { describe, expect, it } from "vitest";

import { fakeHost, mountWith } from "../../../shared/test-support.js";
import { contractorJobOf, routerAt, visitOf } from "../test-support.js";
import JobScreen from "./JobScreen.vue";

async function opened(boot) {
	const host = fakeHost({ get_visit: boot.is_contractor ? contractorJobOf() : visitOf() });
	host.boot = { ...host.boot, ...boot };
	const router = await routerAt("/TASK-1");
	const wrapper = await mountWith(JobScreen, host, { task: "TASK-1" }, [router]);
	return { host, wrapper };
}

describe("one job", () => {
	it("is the technician's screen, with its timer, for a technician", async () => {
		const { wrapper } = await opened({ is_contractor: false });

		expect(wrapper.text()).toContain("Jane Alvarez");
		expect(wrapper.findAll("button[role=radio]").map((tab) => tab.text())).toContain("Finish");
		expect(wrapper.html()).toContain("Parts");
		expect(wrapper.find("[data-installed]").exists()).toBe(false);
	});

	it("is the contractor's screen for a contractor user", async () => {
		const { host, wrapper } = await opened({ is_contractor: true, companies: ["Acme Repair"] });

		await wrapper.findAll("button[role=radio]").find((tab) => tab.text() === "Finish").trigger("click");

		expect(host.call).toHaveBeenCalledWith("get_visit", { task: "TASK-1" });
		expect(wrapper.find("[data-photos]").exists()).toBe(true);
		expect(wrapper.text()).not.toContain("Start timer");
	});
});
