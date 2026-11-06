import { describe, expect, it, vi } from "vitest";

import { pageOptions, serverReason } from "./page_options.js";

const boot = { user: "dan@example.com", brand_name: "Acme Fitness" };
const page = (data) => ({ getElementById: () => ({ textContent: JSON.stringify(data) }) });
// Frappe's `frappe.call` answers `{ message }` through `callback`, or a refusal's response through `error`.
const answering = (message) => vi.fn(({ callback }) => callback({ message }));
const sent = (call) => call.mock.calls.map(([{ method, args }]) => [method, args]);

describe("what the page gives the app", () => {
	it("is the person and branding the page's Python wrote", () => {
		const options = pageOptions(page(boot), { call: vi.fn() });

		expect(options.user).toBe("dan@example.com");
		expect(options.boot).toEqual(boot);
	});

	it("calls the visit API by its short name, and any other call by its own", async () => {
		const call = answering("answer");
		const options = pageOptions(page(boot), { call });

		await options.call("get_visit", { task: "TASK-1" });
		const answer = await options.request("frappe.apps.get_apps");

		expect(answer).toBe("answer");
		expect(sent(call)).toEqual([
			["hub_erp.service.phone_visit.get_visit", { task: "TASK-1" }],
			["frappe.apps.get_apps", undefined],
		]);
		expect(call.mock.calls[0][0].type).toBe("POST");
	});

	it("rejects a refused call with Frappe's answer, so the page can read why", async () => {
		const refusal = { exc_type: "CannotAcceptOnline", _server_messages: JSON.stringify([JSON.stringify({ message: "Please call the office." })]) };
		const options = pageOptions(page(boot), { call: vi.fn(({ error }) => error(refusal)) });

		await expect(options.request("hub_erp.service.contractors.offer_portal.answer_offer")).rejects.toBe(refusal);
	});

	// The website's `frappe.call` (frappe-web.bundle) shows every server message with `frappe.msgprint` unless `error_msg` is set, and
	// has no `silent` option, so a silent call cannot go through it. It goes through `fetch`, like a photo does.
	describe("a silent call", () => {
		const refusal = {
			exc_type: "CannotAcceptOnline",
			_server_messages: JSON.stringify([JSON.stringify({ message: "This job cannot be accepted online. Please call the office." })]),
		};
		const ANSWER = "hub_erp.service.contractors.offer_portal.answer_offer";
		const websiteFrappe = () => {
			const frappe = { csrf_token: "token-1", msgprint: vi.fn() };
			frappe.call = vi.fn(({ callback, error }) => {
				frappe.msgprint(JSON.parse(refusal._server_messages));
				error(refusal);
				callback?.({});
			});
			return frappe;
		};
		const fetching = (ok, answer) => vi.fn(async () => ({ ok, json: async () => answer }));

		it("rejects with the server's answer and opens no Frappe dialog for a refusal", async () => {
			const frappe = websiteFrappe();
			const options = pageOptions(page(boot), frappe, fetching(false, refusal));

			await expect(options.request(ANSWER, { offer: "OFFER-1" }, { silent: true })).rejects.toEqual(refusal);

			expect(frappe.msgprint).not.toHaveBeenCalled();
		});

		it("posts the arguments as JSON to the method with the page's CSRF token, and resolves with the message", async () => {
			const fetcher = fetching(true, { message: "Accepted" });
			const options = pageOptions(page(boot), websiteFrappe(), fetcher);

			const answer = await options.request(ANSWER, { offer: "OFFER-1", accepted: 1, reason: undefined }, { silent: true });

			expect(answer).toBe("Accepted");
			const [url, init] = fetcher.mock.calls[0];
			expect(url).toBe(`/api/method/${ANSWER}`);
			expect(init.method).toBe("POST");
			expect(init.headers["X-Frappe-CSRF-Token"]).toBe("token-1");
			expect(init.headers["Content-Type"]).toBe("application/json");
			expect(JSON.parse(init.body)).toEqual({ offer: "OFFER-1", accepted: 1 });
		});

		it("rejects when the answer cannot be read, so the page says its general sentence", async () => {
			const unreadable = vi.fn(async () => ({ ok: false, json: async () => Promise.reject(new SyntaxError("bad json")) }));
			const options = pageOptions(page(boot), websiteFrappe(), unreadable);

			await expect(options.request(ANSWER, {}, { silent: true })).rejects.toEqual({});
		});

		it("leaves every other call to Frappe, which shows the server's reason", async () => {
			const frappe = websiteFrappe();
			frappe.call = vi.fn(({ callback }) => callback({ message: "ok" }));
			const fetcher = fetching(true, {});
			const options = pageOptions(page(boot), frappe, fetcher);

			await options.call("finish_visit", { task: "TASK-1" });

			expect(frappe.call).toHaveBeenCalledTimes(1);
			expect(fetcher).not.toHaveBeenCalled();
		});
	});

	it("calls the contractor API, under the same short names, for a contractor user", async () => {
		const call = answering("answer");
		const options = pageOptions(page({ ...boot, is_contractor: true }), { call });

		await options.call("get_visit", { task: "TASK-1" });

		expect(sent(call)).toEqual([["hub_erp.service.contractors.portal.get_visit", { task: "TASK-1" }]]);
	});
});

describe("posting a file", () => {
	const frappe = { call: vi.fn(), csrf_token: "token-1" };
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
