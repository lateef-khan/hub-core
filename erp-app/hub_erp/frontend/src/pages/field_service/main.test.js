import { flushPromises } from "@vue/test-utils";
import { createMemoryHistory } from "vue-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeHost } from "../../shared/test-support.js";
import { visitOf } from "./test-support.js";

// main.js puts `mount` on `window.hub_erp.field_service`, as the page's own start finds it.
import { start } from "./main.js";

const { mount } = window.hub_erp.field_service;

let host;
let app;
afterEach(() => {
	app?.destroy();
	host?.remove();
});

function mountApp({ answers = {}, boot = {}, path = "/" } = {}) {
	host = document.createElement("div");
	document.body.append(host);

	const fake = fakeHost({ my_visits: { groups: [] }, get_visit: visitOf(), ...answers });
	fake.boot = { ...fake.boot, ...boot };

	const history = createMemoryHistory("/field-service");
	history.push(path);
	app = mount(host, { ...fake, history });

	return { fake };
}

const dayTabs = () => [...host.querySelectorAll("[data-day-tabs] button[role=radio]")].map((tab) => tab.textContent.trim());
const placeTabs = () => [...host.querySelectorAll("[data-places] button[role=radio]")].map((tab) => tab.textContent.trim());

describe("the page's app", () => {
	it("is under the page's own class, so frappe-ui's styles reach only it", () => {
		mountApp();
		expect(host.classList.contains("hub-ui")).toBe(true);
	});

	it("shows the job list with the day tabs as a row at the top", async () => {
		mountApp();
		await flushPromises();

		expect(host.textContent).toContain("No jobs.");
		expect(dayTabs()).toEqual(["Today", "Earlier", "Later", "No day planned", "Done"]);
	});

	it("has a Back to jobs link on a job, and opens the job list from it", async () => {
		mountApp({ path: "/TASK-1" });
		await flushPromises();

		const back = [...host.querySelectorAll("button")].find((button) => button.textContent.includes("Back to jobs"));
		expect(back).toBeDefined();
		back.click();
		await flushPromises();

		expect(host.textContent).toContain("No jobs.");
	});

	it("shows a red bar with Retry when the browser is offline, and reads the list again on Retry", async () => {
		const { fake } = mountApp();
		await flushPromises();
		const reads = () => fake.call.mock.calls.filter(([name]) => name === "my_visits").length;
		expect(host.querySelector("[data-offline]")).toBeNull();

		vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
		window.dispatchEvent(new Event("offline"));
		await flushPromises();
		expect(host.querySelector("[data-offline]").textContent).toContain("No connection. Your changes are not saved.");

		vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(true);
		const retry = [...host.querySelectorAll("[data-offline] button")].find((button) => button.textContent.trim() === "Retry");
		retry.click();
		await flushPromises();

		expect(host.querySelector("[data-offline]")).toBeNull();
		expect(reads()).toBe(2);
	});
});

// A contractor user is the person the boot data says `is_contractor` for; its calls are the job API's, and the money calls go through
// `request`.
const contractor = { is_contractor: true, companies: ["Acme Repair"], is_desk_user: false };
const contractorAnswers = {
	my_visits: { groups: [] },
	done_visits: { visits: [], has_more: false },
	my_offers: { offers: [] },
};

describe("a contractor user's frame", () => {
	it("has Jobs, Purchase Orders and Invoices as a row of tabs at the top, and the day tabs under Jobs", async () => {
		mountApp({ answers: contractorAnswers, boot: contractor });
		await flushPromises();

		expect(placeTabs()).toEqual(["Jobs", "Purchase Orders", "Invoices"]);
		expect(dayTabs()).toEqual(["Offers", "Today", "Earlier", "Later", "No day planned", "Done"]);
	});

	it("gives a technician no row of places, since Jobs is all they have", async () => {
		mountApp();
		await flushPromises();

		expect(host.querySelector("[data-places]")).toBeNull();
	});

	it("opens the orders from the row of places and keeps the row there", async () => {
		const { fake } = mountApp({ answers: contractorAnswers, boot: contractor });
		fake.request.mockImplementation(async () => ({ orders: [], has_more: false }));
		await flushPromises();

		[...host.querySelectorAll("[data-places] button[role=radio]")].find((tab) => tab.textContent.includes("Purchase Orders")).click();
		await flushPromises();

		expect(host.textContent).toContain("Purchase Orders");
		expect(placeTabs()).toEqual(["Jobs", "Purchase Orders", "Invoices"]);
		expect(host.querySelector("[data-day-tabs]")).toBeNull();
	});

	it("sends a technician who types the address of the orders or the invoices to the job list", async () => {
		for (const path of ["/orders", "/invoices", "/invoices/PINV-1"]) {
			mountApp({ path });
			await flushPromises();

			expect(host.textContent, path).toContain("No jobs.");
			app.destroy();
			host.remove();
		}
	});
});

// Frappe's page writes `frappe.csrf_token` after the page's own scripts (templates/base.html), and a signed-in staff user's session
// refuses a call without it with HTTP 400. So the app starts when the page has been read, and a refused call ends in the error state.
describe("the page's start", () => {
	let page;
	let started;
	afterEach(() => {
		started?.destroy();
		page?.remove();
	});

	function loadingPage() {
		page = document.createElement("div");
		page.innerHTML = `<div id="field-service"></div><script type="application/json" id="field-service-boot">${JSON.stringify({
			user: "dan@example.com",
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

	const answer = (ok, status, body) => vi.fn(async () => ({ ok, status, json: async () => body }));
	const sentToken = (fetcher, method) =>
		fetcher.mock.calls.find(([url]) => url.endsWith(method))?.[1].headers["X-Frappe-CSRF-Token"];

	it("makes its first calls only once the page has its token, and sends it", async () => {
		const frappe = { csrf_token: undefined, msgprint: vi.fn() };
		const fetcher = answer(true, 200, { message: { groups: [] } });
		const doc = loadingPage();

		started = start(doc, frappe, fetcher);
		await flushPromises();
		expect(fetcher).not.toHaveBeenCalled();

		frappe.csrf_token = "token-1";
		doc.finishReading();
		await flushPromises();

		expect(sentToken(fetcher, "phone_visit.my_visits")).toBe("token-1");
		expect(page.textContent).toContain("No jobs.");
	});

	it("shows the error and Try again, not grey boxes, when the server refuses the job list", async () => {
		const frappe = { csrf_token: "token-1", msgprint: vi.fn() };
		const refusal = { exc_type: "CSRFTokenError", _server_messages: JSON.stringify([JSON.stringify({ message: "Invalid Request" })]) };
		const doc = loadingPage();

		started = start(doc, frappe, answer(false, 400, refusal));
		doc.finishReading();
		await flushPromises();

		expect(page.textContent).toContain("The jobs did not load.");
		expect(page.textContent).toContain("Try again");
		expect(page.querySelector("[aria-busy=true]")).toBeNull();
	});

	it("starts at once when the page has been read already", async () => {
		const doc = { ...loadingPage(), readyState: "interactive" };

		started = start(doc, { csrf_token: "token-1", msgprint: vi.fn() }, answer(true, 200, { message: { groups: [] } }));
		await flushPromises();

		expect(page.textContent).toContain("No jobs.");
	});
});
