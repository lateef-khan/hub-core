import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

// main.js puts `mount` on `window.hub_erp.address_suggestions`, as the loader (public/js/address_autocomplete.js) finds it.
import "./main.js";

const { mount } = window.hub_erp.address_suggestions;

let host;
let input;
afterEach(() => {
	host?.remove();
	input?.remove();
});

describe("the address suggestions' app", () => {
	it("draws in the element, under the class frappe-ui's styles are scoped to, and lets go of the box once destroyed", async () => {
		input = document.createElement("input");
		input.value = "1313 Broad";
		host = document.createElement("div");
		document.body.append(input, host);
		input.focus();
		const first = {
			text: "1313 Broad",
			answer: { enabled: true, answered: true, places: [{ id: "a", main: "1313 Broadway", sub: "Tacoma" }], credit: null, osm: true },
		};

		const app = mount(host, { input, first }, { suggest: async () => first.answer, pick: async () => null, fill: () => {} });
		await flushPromises();
		expect(host.classList.contains("hub-ui")).toBe(true);
		expect(host.textContent).toContain("1313 Broadway");

		app.destroy();
		expect(host.textContent).toBe("");
	});
});
