import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";

import { HOST } from "../../../shared/host.js";
import { fakeHost } from "../../../shared/test-support.js";
import { DESKTOP } from "../lib/context.js";
import { routerAt } from "../test-support.js";
import JobsPage from "./JobsPage.vue";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

async function page(path = "/", { desktop = true } = {}) {
	const host = fakeHost({ my_visits: { groups: [] }, done_visits: { visits: [], has_more: false } });
	const router = await routerAt(path);
	const wrapper = mount(JobsPage, { global: { plugins: [router], provide: { [HOST]: host, [DESKTOP]: ref(desktop) } } });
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

	it("has the five tabs on a computer, and opens Done from one", async () => {
		const { router, wrapper } = await page();
		const tabs = wrapper.findAll("button[role=radio]").map((tab) => tab.text());
		expect(tabs).toEqual(["Today", "Earlier", "Later", "No day planned", "Done"]);

		await wrapper.findAll("button[role=radio]")[4].trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.query.tab).toBe("done");
		expect(wrapper.text()).toContain("No finished jobs.");
	});

	it("opens Today for a tab the address does not know", async () => {
		const { wrapper } = await page("/?tab=sometime");

		const checked = wrapper.findAll("button[role=radio]").filter((tab) => tab.attributes("aria-checked") === "true");
		expect(checked.map((tab) => tab.text())).toEqual(["Today"]);
	});

	it("leaves the tabs to the phone's bottom bar", async () => {
		const { wrapper } = await page("/", { desktop: false });

		expect(wrapper.findAll("button[role=radio]")).toHaveLength(0);
	});
});
