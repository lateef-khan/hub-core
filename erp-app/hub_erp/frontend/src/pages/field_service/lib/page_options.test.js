import { describe, expect, it, vi } from "vitest";

import { pageOptions, serverReason } from "./page_options.js";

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

	it("calls the contractor API, under the same short names, for a contractor user", async () => {
		const xcall = vi.fn(async () => "answer");
		const options = pageOptions(page({ ...boot, is_contractor: true }), { xcall });

		await options.call("get_visit", { task: "TASK-1" });

		expect(xcall).toHaveBeenCalledWith("hub_erp.service.contractors.portal.get_visit", { task: "TASK-1" });
	});
});

describe("posting a file", () => {
	const frappe = { xcall: vi.fn(), csrf_token: "token-1" };
	const file = new File(["bytes"], "belt.jpg", { type: "image/jpeg" });
	const answered = (ok, answer, statusText = "") => vi.fn(async () => ({ ok, statusText, json: async () => answer }));

	it("sends the file and the other fields to the contractor API's call with the page's CSRF token, and returns the answer", async () => {
		const fetcher = answered(true, { message: { photos: [] } });
		const options = pageOptions(page({ ...boot, is_contractor: true }), frappe, fetcher);

		const photos = await options.upload("upload_photo", file, { task: "TASK-1" });

		expect(photos).toEqual({ photos: [] });
		const [url, init] = fetcher.mock.calls[0];
		expect(url).toBe("/api/method/hub_erp.service.contractors.portal.upload_photo");
		expect(init.method).toBe("POST");
		expect(init.headers["X-Frappe-CSRF-Token"]).toBe("token-1");
		expect(init.body.get("task")).toBe("TASK-1");
		expect(init.body.get("file").name).toBe("belt.jpg");
	});

	it("throws the reason the server gave", async () => {
		const reason = JSON.stringify([JSON.stringify({ message: "A job has at most 10 photos." })]);
		const options = pageOptions(page({ ...boot, is_contractor: true }), frappe, answered(false, { _server_messages: reason }));

		await expect(options.upload("upload_photo", file)).rejects.toThrow("A job has at most 10 photos.");
	});

	it("throws the status text when the server gave no reason", async () => {
		const options = pageOptions(page({ ...boot, is_contractor: true }), frappe, answered(false, {}, "Forbidden"));

		await expect(options.upload("upload_photo", file)).rejects.toThrow("Forbidden");
	});
});

describe("the reason of a refused call", () => {
	it("joins the messages Frappe sends", () => {
		const messages = JSON.stringify([JSON.stringify({ message: "One." }), JSON.stringify({ message: "Two." })]);

		expect(serverReason({ _server_messages: messages })).toBe("One. Two.");
	});

	it("is empty when there are none, or they cannot be read", () => {
		expect(serverReason({})).toBe("");
		expect(serverReason({ _server_messages: "not json" })).toBe("");
	});
});
