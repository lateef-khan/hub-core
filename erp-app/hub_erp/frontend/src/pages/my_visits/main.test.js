import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import { memoryStorage } from "../../shared/test-support.js";
import { visitOf } from "./test-support.js";

// main.js puts `mount` on `window.hub_erp.my_visits`, as the Desk page finds it.
import "./main.js";

const { mount } = window.hub_erp.my_visits;

let host;
afterEach(() => {
	host?.remove();
});

function mountApp() {
	host = document.createElement("div");
	document.body.append(host);
	const call = vi.fn(async (method) => (method === "my_visits" ? { groups: [] } : visitOf()));
	const app = mount(host, { call, open: vi.fn(), user: "dan@example.com", storage: memoryStorage(), go: vi.fn() });
	return { app, call };
}

const loaded = (call, method) => call.mock.calls.filter(([name]) => name === method).length;

describe("the page's app", () => {
	it("is under the page's own class, so frappe-ui's styles reach only it", () => {
		mountApp();
		expect(host.classList.contains("hub-ui")).toBe(true);
		expect(host.classList.contains("hub-page")).toBe(true);
	});

	it("shows the list for no task and the visit for a task", async () => {
		const { app } = mountApp();

		app.show([]);
		await flushPromises();
		expect(host.textContent).toContain("No visits are assigned to you.");

		app.show(["TASK-1"]);
		await flushPromises();
		expect(host.textContent).toContain("Jane Alvarez");
	});

	it("reads the list again each time the page shows it, so a visit that was completed is gone", async () => {
		const { app, call } = mountApp();

		app.show([]);
		await flushPromises();
		app.show([]);
		await flushPromises();

		expect(loaded(call, "my_visits")).toBe(2);
	});

	it("keeps an open visit, and what was typed in it, when the page shows it again", async () => {
		const { app, call } = mountApp();
		app.show(["TASK-1"]);
		await flushPromises();
		const notes = host.querySelector("textarea");
		notes.value = "Replaced the belt";
		notes.dispatchEvent(new Event("input"));

		app.show(["TASK-1"]);
		await flushPromises();

		expect(loaded(call, "get_visit")).toBe(1);
		expect(host.querySelector("textarea").value).toBe("Replaced the belt");
	});

	it("opens another visit afresh", async () => {
		const { app, call } = mountApp();
		app.show(["TASK-1"]);
		await flushPromises();
		app.show(["TASK-2"]);
		await flushPromises();

		expect(call.mock.calls.filter(([name]) => name === "get_visit").map(([, args]) => args.task)).toEqual(["TASK-1", "TASK-2"]);
	});
});
