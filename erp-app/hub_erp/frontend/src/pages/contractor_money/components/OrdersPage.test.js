import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { mountWith } from "../../../shared/test-support.js";
import { moneyHost, orderOf, routerAt } from "../test-support.js";
import OrdersPage from "./OrdersPage.vue";

beforeEach(() => {
	vi.useFakeTimers();
	// jsdom lays nothing out: the page's scroll box gets a size, so the list draws its rows.
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(800);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(400);
});

afterEach(() => {
	vi.useRealTimers();
	vi.restoreAllMocks();
});

async function page(answers, path = "/purchase-orders") {
	const host = moneyHost({ my_orders: { orders: [orderOf()], has_more: false }, ...answers });
	const router = await routerAt(path);
	const wrapper = await mountWith(OrdersPage, host, {}, [router]);
	return { host, router, wrapper };
}

const asked = (host) => host.request.mock.calls.map(([, args]) => args);
const tabs = (wrapper) => wrapper.findAll("button[role=radio]");

describe("the Purchase Orders page", () => {
	it("lists the orders still to bill, each with its number, job, visit day, amount, share billed and a PDF", async () => {
		const { host, wrapper } = await page();

		expect(asked(host)).toEqual([{ tab: "to_bill", search: undefined, start: 0 }]);
		const row = wrapper.get("li").text();
		expect(row).toContain("PO-00042");
		expect(row).toContain("Dana Ortiz · Treadmill TR-50");
		expect(row).toContain("Nov 3, 2026");
		expect(row).toContain("$145.00");
		expect(row).toContain("0% billed");
		expect(wrapper.findAll("li a").at(-1).attributes("href")).toBe("/printview?doctype=Purchase%20Order&name=PO-00042");
	});

	it("opens an order from its number", async () => {
		const { wrapper } = await page();

		expect(wrapper.get("li a").attributes("href")).toBe("/purchase-orders/PO-00042");
	});

	it("has the two tabs To bill and Billed, and reads the other one from the server", async () => {
		const { host, router, wrapper } = await page();
		expect(tabs(wrapper).map((tab) => tab.text())).toEqual(["To bill", "Billed"]);

		await tabs(wrapper)[1].trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.query.tab).toBe("billed");
		expect(asked(host).at(-1)).toEqual({ tab: "billed", search: undefined, start: 0 });
	});

	it("shows a dash for an order that has no job", async () => {
		const { wrapper } = await page({ my_orders: { orders: [orderOf({ job: null })], has_more: false } });

		expect(wrapper.get("li").text()).toContain("Job -");
	});

	it("shows the job's number in place of a customer the server left out", async () => {
		const job = { task: "TASK-1", customer_name: null, unit: "Treadmill TR-50", visit_day: null };
		const { wrapper } = await page({ my_orders: { orders: [orderOf({ job })], has_more: false } });

		expect(wrapper.get("li").text()).toContain("TASK-1 · Treadmill TR-50");
	});

	it("searches after the person stops typing, and keeps the search in the address", async () => {
		const { host, router, wrapper } = await page();

		await wrapper.get("input").setValue("dana");
		expect(asked(host)).toHaveLength(1);
		await vi.advanceTimersByTimeAsync(300);
		await flushPromises();

		expect(router.currentRoute.value.query.q).toBe("dana");
		expect(asked(host).at(-1)).toEqual({ tab: "to_bill", search: "dana", start: 0 });
	});

	it("says there is nothing to bill, and nothing billed", async () => {
		const { wrapper } = await page({ my_orders: { orders: [], has_more: false } });
		expect(wrapper.get("[data-empty]").text()).toBe("No orders to bill.");

		await tabs(wrapper)[1].trigger("click");
		await flushPromises();
		expect(wrapper.get("[data-empty]").text()).toBe("No billed orders.");
	});

	it("loads the next page when the end of the list is on screen, and stops at the last page", async () => {
		const orders = (count, from = 0) => Array.from({ length: count }, (_, index) => orderOf({ name: `PO-${from + index}` }));
		const pages = [{ orders: orders(2), has_more: true }, { orders: orders(1, 2), has_more: false }];
		const { host, wrapper } = await page({ my_orders: () => pages.shift() });
		await flushPromises();

		expect(asked(host).map((args) => args.start)).toEqual([0, 2]);
		expect(wrapper.findAll("li")).toHaveLength(3);
	});

	it("says the orders did not load, and loads them again on Try again", async () => {
		let attempts = 0;
		const { wrapper } = await page({
			my_orders: () => {
				attempts += 1;
				if (attempts === 1) throw new Error("offline");
				return { orders: [orderOf()], has_more: false };
			},
		});
		expect(wrapper.text()).toContain("The orders did not load.");

		await wrapper.findAll("button").find((button) => button.text() === "Try again").trigger("click");
		await flushPromises();

		expect(wrapper.findAll("li")).toHaveLength(1);
	});
});
