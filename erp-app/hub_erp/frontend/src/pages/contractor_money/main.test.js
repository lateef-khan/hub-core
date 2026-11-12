import { flushPromises } from "@vue/test-utils";
import { createMemoryHistory } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { invoiceOf, invoicePageOf, moneyHost, orderOf, orderPageOf } from "./test-support.js";

// main.js puts `mount` on `window.hub_erp.contractor_money`, as the page's own start finds it.
import { start } from "./main.js";

const { mount } = window.hub_erp.contractor_money;

let host;
let app;
beforeEach(() => {
	// jsdom lays nothing out: the page's scroll box gets a size, so the list draws its rows.
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(800);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(400);
});
afterEach(() => {
	app?.destroy();
	host?.remove();
	vi.restoreAllMocks();
});

function mountApp(path) {
	host = document.createElement("div");
	document.body.append(host);

	const fake = moneyHost({
		my_orders: { orders: [orderOf()], has_more: false },
		get_order: orderPageOf(),
		my_invoices: { invoices: [invoiceOf()], has_more: false },
		invoice_totals: { not_paid: 175, overdue: 0, paid_last_30_days: 0, currency: "USD" },
		get_invoice: invoicePageOf(),
	});
	const history = createMemoryHistory();
	history.push(path);
	app = mount(host, { ...fake, history });

	return { fake };
}

describe("the page's app", () => {
	it("is under the page's own class, so frappe-ui's styles reach only it", () => {
		mountApp("/purchase-orders");
		expect(host.classList.contains("hub-ui")).toBe(true);
	});

	it("opens the orders at the Purchase Orders row's address", async () => {
		mountApp("/purchase-orders");
		await flushPromises();

		expect(host.querySelector("h1").textContent).toBe("Purchase Orders");
		expect(host.textContent).toContain("PO-00042");
	});

	it("opens one order at the address under that row", async () => {
		mountApp("/purchase-orders/PO-00031");
		await flushPromises();

		expect(host.querySelector("[data-head]").textContent).toContain("PO-00031");
	});

	it("opens the invoices at the Purchase Invoices row's address", async () => {
		mountApp("/purchase-invoices");
		await flushPromises();

		expect(host.querySelector("h1").textContent).toBe("Purchase Invoices");
		expect(host.textContent).toContain("PINV-00091");
	});

	it("opens one invoice at the address under that row", async () => {
		mountApp("/purchase-invoices/PINV-00082");
		await flushPromises();

		expect(host.querySelector("[data-head]").textContent).toContain("PINV-00082");
	});

	it("opens the orders from any other address, such as the page's own name", async () => {
		mountApp("/contractor_money");
		await flushPromises();

		expect(host.querySelector("h1").textContent).toBe("Purchase Orders");
	});

	it("goes from an order to the invoice that bills it and back with the router, with no page load", async () => {
		mountApp("/purchase-orders/PO-00031");
		await flushPromises();

		host.querySelector("[data-invoices] a").click();
		await flushPromises();
		expect(host.querySelector("[data-head]").textContent).toContain("PINV-00082");

		[...host.querySelectorAll("a")].find((link) => link.textContent.includes("PO-00031")).click();
		await flushPromises();
		expect(host.querySelector("[data-head]").textContent).toContain("PO-00031");
	});

	it("shows a red bar with Retry when the browser is offline, and reads the list again on Retry", async () => {
		const { fake } = mountApp("/purchase-orders");
		await flushPromises();
		const reads = () => fake.request.mock.calls.filter(([name]) => name.endsWith(".my_orders")).length;
		expect(host.querySelector("[data-offline]")).toBeNull();

		vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
		window.dispatchEvent(new Event("offline"));
		await flushPromises();
		expect(host.querySelector("[data-offline]").textContent).toContain("No connection.");

		vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(true);
		const retry = [...host.querySelectorAll("[data-offline] button")].find((button) => button.textContent.trim() === "Retry");
		retry.click();
		await flushPromises();

		expect(host.querySelector("[data-offline]")).toBeNull();
		expect(reads()).toBe(2);
	});
});

// Frappe's page writes `frappe.csrf_token` after the page's own scripts (templates/base.html), and a signed-in user's session refuses
// a call without it with HTTP 400. So the app starts when the page has been read.
describe("the page's start", () => {
	let page;
	let started;
	afterEach(() => {
		started?.destroy();
		page?.remove();
	});

	function loadingPage() {
		page = document.createElement("div");
		page.innerHTML = `<div id="contractor-money"></div><script type="application/json" id="contractor-money-boot">${JSON.stringify({
			user: "sam@acme.example",
		})}</script>`;
		document.body.append(page);
		const waiting = [];
		return {
			readyState: "loading",
			getElementById: (id) => page.querySelector(`#${id}`),
			addEventListener: (type, listener) => waiting.push([type, listener]),
			// The browser reads the rest of the page, runs Frappe's token script, and then fires this.
			finishReading() {
				waiting.filter(([type]) => type === "DOMContentLoaded").forEach(([, listener]) => listener());
			},
		};
	}

	it("makes its first call only once the page has its token, and sends it", async () => {
		window.history.pushState({}, "", "/purchase-orders");
		const frappe = { csrf_token: undefined, msgprint: vi.fn() };
		const fetcher = vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ message: { orders: [], has_more: false } }) }));
		const doc = loadingPage();

		started = start(doc, frappe, fetcher);
		await flushPromises();
		expect(fetcher).not.toHaveBeenCalled();

		frappe.csrf_token = "token-1";
		doc.finishReading();
		await flushPromises();

		const [url, init] = fetcher.mock.calls[0];
		expect(url).toBe("/api/method/hub_erp.service.contractors.money.my_orders");
		expect(init.headers["X-Frappe-CSRF-Token"]).toBe("token-1");
		expect(page.textContent).toContain("No orders to bill.");
	});
});
