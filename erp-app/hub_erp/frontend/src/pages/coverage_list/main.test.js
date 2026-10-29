import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

// main.js puts `mount` on `window.hub_erp.coverage_list`, as the Desk script finds it.
import "./main.js";

const { mount } = window.hub_erp.coverage_list;

let host;
afterEach(() => {
	host?.remove();
});

describe("the coverage list's app", () => {
	it("draws the rows in the element, under the class frappe-ui's styles are scoped to, and is gone once destroyed", async () => {
		host = document.createElement("div");
		document.body.append(host);

		const app = mount(host, [{ component: "Parts", covered_until: "2036-10-17", covered: 1, lifetime: 0 }], { formatDate: () => "10-17-2036" });
		await flushPromises();
		expect(host.classList.contains("hub-ui")).toBe(true);
		expect(host.textContent).toContain("10-17-2036");

		app.destroy();
		expect(host.textContent).toBe("");
	});
});
