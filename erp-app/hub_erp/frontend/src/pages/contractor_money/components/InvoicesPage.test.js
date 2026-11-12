import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { mountWith } from "../../../shared/test-support.js";
import { invoiceOf, moneyHost, routerAt } from "../test-support.js";
import InvoicesPage from "./InvoicesPage.vue";

const TOTALS = { not_paid: 520, overdue: 0, paid_last_30_days: 375, currency: "USD" };

beforeEach(() => {
	vi.useFakeTimers();
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(800);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(400);
});

afterEach(() => {
	vi.useRealTimers();
	vi.restoreAllMocks();
});

async function page(answers, path = "/purchase-invoices") {
	const host = moneyHost({ my_invoices: { invoices: [invoiceOf()], has_more: false }, invoice_totals: TOTALS, ...answers });
	const router = await routerAt(path);
	const wrapper = await mountWith(InvoicesPage, host, {}, [router]);
	return { host, router, wrapper };
}

const asked = (host, name = "my_invoices") =>
	host.request.mock.calls.filter(([method]) => method.endsWith(`.${name}`)).map(([, args]) => args);
const tabs = (wrapper) => wrapper.findAll("button[role=radio]");

describe("the Purchase Invoices page", () => {
	it("shows what is not paid, what is overdue and what was paid in the last 30 days", async () => {
		const { wrapper } = await page();

		const totals = wrapper.get("[data-totals]").text();
		expect(totals).toContain("Not paid");
		expect(totals).toContain("$520.00");
		expect(totals).toContain("Overdue");
		expect(totals).toContain("$0.00");
		expect(totals).toContain("Paid, last 30 days");
		expect(totals).toContain("$375.00");
	});

	it("still lists the invoices when the totals did not load", async () => {
		const { wrapper } = await page({
			invoice_totals: () => {
				throw new Error("offline");
			},
		});

		expect(wrapper.find("[data-totals]").exists()).toBe(false);
		expect(wrapper.findAll("li")).toHaveLength(1);
	});

	it("lists the invoices not paid, each with its job, date, due date, amount, status and a PDF", async () => {
		const { host, wrapper } = await page();

		expect(asked(host)).toEqual([{ tab: "not_paid", search: undefined, start: 0 }]);
		const row = wrapper.get("li").text();
		expect(row).toContain("PINV-00091");
		expect(row).toContain("Dana Ortiz · Treadmill TR-50");
		expect(row).toContain("Oct 28, 2026 · Due Dec 3, 2026");
		expect(row).toContain("$175.00");
		expect(row).toContain("Unpaid");
		expect(wrapper.findAll("li a").at(-1).attributes("href")).toBe("/printview?doctype=Purchase%20Invoice&name=PINV-00091");
	});

	it("opens an invoice from its number", async () => {
		const { wrapper } = await page();

		expect(wrapper.get("li a").attributes("href")).toBe("/purchase-invoices/PINV-00091");
	});

	// The green badge says Paid once; the line next to it says only when and by which check.
	it("shows the Paid badge once, with when and by which check the invoice was paid, and the badge alone when the server has neither", async () => {
		const paid = invoiceOf({ name: "PINV-00082", status: "Paid", outstanding_amount: 0, paid_on: "2026-10-30", check_no: "10233" });
		const bare = invoiceOf({ name: "PINV-00070", status: "Paid", outstanding_amount: 0 });
		const { wrapper } = await page({ my_invoices: { invoices: [paid, bare], has_more: false } }, "/purchase-invoices?tab=paid");

		const [first, second] = wrapper.findAll("li").map((row) => row.text());
		expect(first.match(/Paid/g)).toHaveLength(1);
		expect(first).toContain("Oct 30, 2026 · check 10233");
		expect(second.match(/Paid/g)).toHaveLength(1);
		expect(second).not.toContain("check");
		expect(wrapper.findAll("[data-paid]")).toHaveLength(1);
	});

	it("shows a dash for an invoice that has no job", async () => {
		const { wrapper } = await page({ my_invoices: { invoices: [invoiceOf({ job: null })], has_more: false } });

		expect(wrapper.get("li").text()).toContain("Job -");
	});

	it("has the tabs Not paid, Paid and All, and reads the one chosen from the server", async () => {
		const { host, router, wrapper } = await page();
		expect(tabs(wrapper).map((tab) => tab.text())).toEqual(["Not paid", "Paid", "All"]);

		await tabs(wrapper)[2].trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.query.tab).toBe("all");
		expect(asked(host).at(-1)).toEqual({ tab: "all", search: undefined, start: 0 });
	});

	it("searches after the person stops typing", async () => {
		const { host, wrapper } = await page();

		await wrapper.get("input").setValue("ortiz");
		await vi.advanceTimersByTimeAsync(300);
		await flushPromises();

		expect(asked(host).at(-1)).toEqual({ tab: "not_paid", search: "ortiz", start: 0 });
	});

	it("says there are no invoices", async () => {
		const { wrapper } = await page({ my_invoices: { invoices: [], has_more: false } });

		expect(wrapper.get("[data-empty]").text()).toBe("No invoices.");
	});

	it("loads the next page when the end of the list is on screen", async () => {
		const invoices = (count, from = 0) => Array.from({ length: count }, (_, index) => invoiceOf({ name: `PINV-${from + index}` }));
		const pages = [{ invoices: invoices(2), has_more: true }, { invoices: invoices(1, 2), has_more: false }];
		const { host, wrapper } = await page({ my_invoices: () => pages.shift() });
		await flushPromises();

		expect(asked(host).map((args) => args.start)).toEqual([0, 2]);
		expect(wrapper.findAll("li")).toHaveLength(3);
	});
});
