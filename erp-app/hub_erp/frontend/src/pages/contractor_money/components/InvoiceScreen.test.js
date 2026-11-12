import { flushPromises } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import { mountWith } from "../../../shared/test-support.js";
import { invoicePageOf, moneyHost, routerAt } from "../test-support.js";
import InvoiceScreen from "./InvoiceScreen.vue";

async function screen(answer = invoicePageOf()) {
	const host = moneyHost({ get_invoice: answer });
	const router = await routerAt("/purchase-invoices/PINV-00082");
	const wrapper = await mountWith(InvoiceScreen, host, { name: "PINV-00082" }, [router]);
	return { host, wrapper };
}

describe("one invoice", () => {
	it("asks for the invoice named in the address", async () => {
		const { host } = await screen();

		expect(host.request).toHaveBeenCalledWith("hub_erp.service.contractors.money.get_invoice", { name: "PINV-00082" });
	});

	it("shows its number, status, amount and dates", async () => {
		const { wrapper } = await screen();

		const head = wrapper.get("[data-head]").text();
		expect(head).toContain("PINV-00082");
		expect(head).toContain("Paid");
		expect(head).toContain("$145.00");
		expect(head).toContain("Due Nov 20, 2026");
	});

	it("lists its lines with the quantity, rate and amount", async () => {
		const { wrapper } = await screen();

		const [fee, labor] = wrapper.findAll("[data-line]").map((line) => line.text());
		expect(fee).toContain("Visit fee");
		expect(fee).toContain("1 × $85.00");
		expect(fee).toContain("$85.00");
		expect(labor).toContain("Labor hour");
		expect(labor).toContain("1 × $60.00");
	});

	it("shows the job: its number, customer, unit and Purchase Order", async () => {
		const { wrapper } = await screen();

		const job = wrapper.get("[data-job]").text();
		expect(job).toContain("TASK-361");
		expect(job).toContain("Ann Cole");
		expect(job).toContain("Treadmill TR-50");
		expect(job).toContain("PO-00031");
	});

	it("links the job to its job screen", async () => {
		const { wrapper } = await screen();

		expect(wrapper.get("[data-job] a").attributes("href")).toBe("/field-service/TASK-361");
	});

	it("links the Purchase Order to its own page", async () => {
		const { wrapper } = await screen();

		const link = wrapper.findAll("[data-job] a").find((a) => a.text() === "PO-00031");
		expect(link.attributes("href")).toBe("/purchase-orders/PO-00031");
	});

	it("shows no job card for an invoice with no job", async () => {
		const { wrapper } = await screen(invoicePageOf({ job: null }));

		expect(wrapper.find("[data-job]").exists()).toBe(false);
	});

	it("shows the payment: the day, the check no., the amount and the other invoices on the same payment", async () => {
		const { wrapper } = await screen();

		const payment = wrapper.get("[data-payment]").text();
		expect(payment).toContain("Oct 30, 2026");
		expect(payment).toContain("check 10233");
		expect(payment).toContain("$375.00");
		expect(payment).toContain("also pays PINV-00080");
	});

	it("shows no payment card for an invoice with no payment", async () => {
		const { wrapper } = await screen(invoicePageOf({ status: "Unpaid", outstanding_amount: 145, payments: [] }));

		expect(wrapper.find("[data-payment]").exists()).toBe(false);
	});

	it("has a Download PDF link to the print view", async () => {
		const { wrapper } = await screen();

		const link = wrapper.findAll("a").find((a) => a.text() === "Download PDF");
		expect(link.attributes("href")).toBe("/printview?doctype=Purchase%20Invoice&name=PINV-00082");
	});

	it("says the invoice is not available when the server refuses it, and links back to the invoices", async () => {
		const host = moneyHost({
			get_invoice: () => {
				throw { exc_type: "PermissionError" };
			},
		});
		const router = await routerAt("/purchase-invoices/PINV-9");
		const wrapper = await mountWith(InvoiceScreen, host, { name: "PINV-9" }, [router]);
		await flushPromises();

		expect(wrapper.get("[data-missing]").text()).toContain("This invoice is not available.");
		expect(wrapper.findAll("a").find((a) => a.text() === "Purchase Invoices").attributes("href")).toBe("/purchase-invoices");
	});
});
