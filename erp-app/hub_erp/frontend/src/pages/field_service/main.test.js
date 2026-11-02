import { flushPromises } from "@vue/test-utils";
import { createMemoryHistory } from "vue-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeHost } from "../../shared/test-support.js";
import { visitOf } from "./test-support.js";

// main.js puts `mount` on `window.hub_erp.field_service`, as the page's own start finds it.
import "./main.js";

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
function mountApp({ wide = false, answers = {}, boot = {} } = {}) {
	vi.stubGlobal("matchMedia", (query) => ({
		matches: query.includes("min-width") ? wide : false,
		addEventListener() {},
		removeEventListener() {},
	}));
	host = document.createElement("div");
	document.body.append(host);
	const fake = fakeHost({ my_visits: { groups: [] }, get_visit: visitOf(), ...answers });
	fake.boot = { ...fake.boot, ...boot };
	app = mount(host, { ...fake, history: createMemoryHistory("/field-service") });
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
