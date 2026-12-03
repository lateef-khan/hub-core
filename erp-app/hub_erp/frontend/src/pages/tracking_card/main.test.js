import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

// main.js puts `mount` on `window.hub_erp.tracking_card`, as the Desk script finds it.
import "./main.js";

const { mount } = window.hub_erp.tracking_card;

let host;
afterEach(() => {
	host?.remove();
});

describe("the Tracking card's app", () => {
	it("draws the card in the element, under the class frappe-ui's styles are scoped to, and is gone once destroyed", async () => {
		host = document.createElement("div");
		document.body.append(host);

		const answer = { tracking_number: "9400111899223344556677", carrier_name: "USPS", status: "delivered", events: [], link: null, provider: "EasyPost", failure: null };
		const app = mount(host, { trackingNumber: "9400111899223344556677" }, { call: async () => answer, formatDate: (day) => day, formatDateTime: (time) => time });
		await flushPromises();
		expect(host.classList.contains("hub-ui")).toBe(true);
		expect(host.textContent).toContain("Delivered");

		app.destroy();
		expect(host.textContent).toBe("");
	});
});
