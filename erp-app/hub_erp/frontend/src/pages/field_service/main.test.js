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
	vi.unstubAllGlobals();
	document.documentElement.removeAttribute("data-theme");
	document.documentElement.removeAttribute("data-theme-mode");
});

// `wide` is the computer's layout; a phone's matchMedia says the screen is narrow.
function mountApp({ wide = false, answers = {}, boot = {}, path = "/" } = {}) {
	vi.stubGlobal("matchMedia", (query) => ({
		matches: query.includes("min-width") ? wide : false,
		addEventListener() {},
		removeEventListener() {},
	}));
	host = document.createElement("div");
	document.body.append(host);
	const fake = fakeHost({ my_visits: { groups: [] }, get_visit: visitOf(), ...answers });
	fake.boot = { ...fake.boot, ...boot };
	const history = createMemoryHistory("/field-service");
	history.push(path);
	app = mount(host, { ...fake, history });
	return { fake };
}

describe("the page's app", () => {
	it("is under the page's own class, so frappe-ui's styles reach only it", () => {
		mountApp();
		expect(host.classList.contains("hub-ui")).toBe(true);
	});

	it("shows the job list on a phone with the day tabs in the bottom bar", async () => {
		mountApp();
		await flushPromises();

		expect(host.textContent).toContain("No jobs.");
		const bar = host.querySelector("[data-slot=mobile-nav]");
		expect(bar.textContent).toContain("Today");
		expect(bar.textContent).toContain("No day");
		expect(bar.textContent).toContain("Done");
		expect(host.querySelector("[data-slot=sidebar]")).toBeNull();
	});

	it("shows the sidebar and the tabs on a computer", async () => {
		mountApp({ wide: true });
		await flushPromises();

		expect(host.querySelector("[data-slot=sidebar]").textContent).toContain("Jobs");
		expect(host.querySelector("[data-slot=mobile-nav]")).toBeNull();
		expect(host.textContent).toContain("No day planned");
	});

	it("names the company and the person at the top of the sidebar", async () => {
		mountApp({ wide: true });
		await flushPromises();

		const brand = host.querySelector("[data-brand]");
		expect(brand.textContent).toContain("Acme Fitness");
		expect(brand.textContent).toContain("Dan Reyes");
		expect(brand.querySelector("img").getAttribute("src")).toBe("/files/logo.png");
	});

	it("applies the user's theme to the page", () => {
		mountApp({ boot: { desk_theme: "Dark" } });
		expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
		expect(document.documentElement.getAttribute("data-theme-mode")).toBe("dark");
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
	it("has the bottom bar Jobs, Orders, Invoices and More on a phone, and the day tabs as a row at the top of Jobs", async () => {
		mountApp({ answers: contractorAnswers, boot: contractor });
		await flushPromises();

		const bar = host.querySelector("[data-slot=mobile-nav]");
		const items = [...bar.querySelectorAll("[data-slot=mobile-nav-item]")].map((item) => item.textContent.trim());
		expect(items).toEqual(["Jobs", "Orders", "Invoices", "More"]);
		const days = [...host.querySelectorAll("[data-day-tabs] button[role=radio]")].map((tab) => tab.textContent.trim());
		expect(days).toEqual(["Offers", "Today", "Earlier", "Later", "No day planned", "Done"]);
	});

	it("has no brand button at the top of a phone, since More holds the menu", async () => {
		mountApp({ answers: contractorAnswers, boot: contractor });
		await flushPromises();

		expect(host.querySelector("[data-brand]")).toBeNull();
	});

	it("leaves a technician's bottom bar as it is, with the brand button at the top", async () => {
		mountApp();
		await flushPromises();

		const items = [...host.querySelectorAll("[data-slot=mobile-nav-item]")].map((item) => item.textContent.trim());
		expect(items).toEqual(["Today", "Earlier", "Later", "No day", "Done"]);
		expect(host.querySelector("[data-brand]")).not.toBeNull();
		expect(host.querySelector("[data-day-tabs]")).toBeNull();
	});

	it("has Jobs, Purchase Orders and Invoices in the side menu on a computer, and the brand button", async () => {
		mountApp({ wide: true, answers: contractorAnswers, boot: contractor });
		await flushPromises();

		const side = host.querySelector("[data-slot=sidebar]").textContent;
		expect(side).toContain("Jobs");
		expect(side).toContain("Purchase Orders");
		expect(side).toContain("Invoices");
		expect(side).not.toContain("More");
		expect(host.querySelector("[data-brand]")).not.toBeNull();
	});

	it("leaves a technician's side menu as it is", async () => {
		mountApp({ wide: true });
		await flushPromises();

		const side = host.querySelector("[data-slot=sidebar]").textContent;
		expect(side).toContain("Jobs");
		expect(side).not.toContain("Purchase Orders");
		expect(side).not.toContain("Invoices");
	});

	it("opens the orders from the bottom bar and keeps the bar there", async () => {
		const { fake } = mountApp({ answers: contractorAnswers, boot: contractor });
		fake.request.mockImplementation(async () => ({ orders: [], has_more: false }));
		await flushPromises();

		[...host.querySelectorAll("[data-slot=mobile-nav-item]")].find((item) => item.textContent.includes("Orders")).click();
		await flushPromises();

		expect(host.textContent).toContain("Purchase Orders");
		expect(host.querySelector("[data-slot=mobile-nav]")).not.toBeNull();
		expect(host.querySelector("[data-day-tabs]")).toBeNull();
	});

	it("sends a technician who types the address of the orders, the invoices or More to the job list", async () => {
		for (const path of ["/orders", "/invoices", "/invoices/PINV-1", "/more"]) {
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
		vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
		page = document.createElement("div");
		page.innerHTML = `<div id="field-service"></div><script type="application/json" id="field-service-boot">${JSON.stringify({
			user: "dan@example.com",
			desk: { title: "Desk", route: "/desk" },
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
