import { describe, expect, it, vi } from "vitest";

import { pageOptions } from "./page_options.js";

const boot = { user: "dan@example.com", brand_name: "Acme Fitness" };
const page = (data) => ({ getElementById: () => ({ textContent: JSON.stringify(data) }) });

describe("what the page gives the app", () => {
	it("is the person and branding the page's Python wrote", () => {
		const options = pageOptions(page(boot), { xcall: vi.fn() });

		expect(options.user).toBe("dan@example.com");
		expect(options.boot).toEqual(boot);
	});

	it("calls the visit API by its short name, and any other call by its own", async () => {
		const xcall = vi.fn(async () => "answer");
		const options = pageOptions(page(boot), { xcall });

		await options.call("get_visit", { task: "TASK-1" });
		await options.request("frappe.apps.get_apps");

		expect(xcall.mock.calls).toEqual([
			["hub_erp.service.phone_visit.get_visit", { task: "TASK-1" }],
			["frappe.apps.get_apps", undefined],
		]);
	});
});
