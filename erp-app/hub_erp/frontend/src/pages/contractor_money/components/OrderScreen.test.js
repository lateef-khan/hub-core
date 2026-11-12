import { flushPromises } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import { mountWith } from "../../../shared/test-support.js";
import { moneyHost, orderPageOf, routerAt } from "../test-support.js";
import OrderScreen from "./OrderScreen.vue";

async function screen(answer = orderPageOf()) {
	const host = moneyHost({ get_order: answer });
	const router = await routerAt("/purchase-orders/PO-00031");
	const wrapper = await mountWith(OrderScreen, host, { name: "PO-00031" }, [router]);
	return { host, wrapper };
}

describe("one purchase order", () => {
	it("asks for the order named in the address", async () => {
		const { host } = await screen();

		expect(host.request).toHaveBeenCalledWith("hub_erp.service.contractors.money.get_order", { name: "PO-00031" });
	});

	it("shows its number, status, amount, date and share billed", async () => {
		const { wrapper } = await screen();

		const head = wrapper.get("[data-head]").text();
		expect(head).toContain("PO-00031");
		expect(head).toContain("Completed");
		expect(head).toContain("$145.00");
		expect(head).toContain("Oct 10, 2026");
		expect(head).toContain("100% billed");
	});

	it("lists its lines with the quantity, rate and amount", async () => {
		const { wrapper } = await screen();

		const [fee, labor] = wrapper.findAll("[data-line]").map((line) => line.text());
		expect(fee).toContain("Visit fee");
		expect(fee).toContain("1 × $85.00");
		expect(labor).toContain("Labor hour");
		expect(labor).toContain("1 × $60.00");
	});

	it("shows the job and links it to its job screen in Field Service", async () => {
		const { wrapper } = await screen();

		const job = wrapper.get("[data-job]");
		expect(job.text()).toContain("TASK-361");
		expect(job.text()).toContain("Ann Cole");
		expect(job.text()).toContain("Treadmill TR-50");
		expect(job.get("a").attributes("href")).toBe("/field-service/TASK-361");
	});

	it("shows no job card for an order with no job", async () => {
		const { wrapper } = await screen(orderPageOf({ job: null }));

		expect(wrapper.find("[data-job]").exists()).toBe(false);
	});

	it("links each invoice that bills it to the invoice's page", async () => {
		const { wrapper } = await screen(orderPageOf({ invoices: ["PINV-00082", "PINV-00083"] }));

		const links = wrapper.findAll("[data-invoices] a");
		expect(links.map((link) => [link.text(), link.attributes("href")])).toEqual([
			["PINV-00082", "/purchase-invoices/PINV-00082"],
			["PINV-00083", "/purchase-invoices/PINV-00083"],
		]);
	});

	it("shows no invoices card for an order nobody has billed", async () => {
		const { wrapper } = await screen(orderPageOf({ invoices: [], per_billed: 0 }));

		expect(wrapper.find("[data-invoices]").exists()).toBe(false);
	});

	it("has a Download PDF link to the print view", async () => {
		const { wrapper } = await screen();

		const link = wrapper.findAll("a").find((a) => a.text() === "Download PDF");
		expect(link.attributes("href")).toBe("/printview?doctype=Purchase%20Order&name=PO-00031");
	});

	it("says the order is not available when the server refuses it, and links back to the orders", async () => {
		const host = moneyHost({
			get_order: () => {
				throw { exc_type: "PermissionError" };
			},
		});
		const router = await routerAt("/purchase-orders/PO-9");
		const wrapper = await mountWith(OrderScreen, host, { name: "PO-9" }, [router]);
		await flushPromises();

		expect(wrapper.get("[data-missing]").text()).toContain("This purchase order is not available.");
		expect(wrapper.findAll("a").find((a) => a.text() === "Purchase Orders").attributes("href")).toBe("/purchase-orders");
	});

	it("says the order did not load when the call fails for another reason, and loads it again on Try again", async () => {
		let attempts = 0;
		const host = moneyHost({
			get_order: () => {
				attempts += 1;
				if (attempts === 1) throw new Error("offline");
				return orderPageOf();
			},
		});
		const router = await routerAt("/purchase-orders/PO-00031");
		const wrapper = await mountWith(OrderScreen, host, { name: "PO-00031" }, [router]);
		expect(wrapper.text()).toContain("This purchase order did not load.");

		await wrapper.findAll("button").find((button) => button.text() === "Try again").trigger("click");
		await flushPromises();

		expect(wrapper.get("[data-head]").text()).toContain("PO-00031");
	});
});
