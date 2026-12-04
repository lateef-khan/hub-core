import { afterEach, describe, expect, it, vi } from "vitest";

import { pageOptions, serverReason } from "./page_options.js";

const boot = { user: "dan@example.com", is_contractor: false, companies: [] };
const page = (data) => ({ getElementById: () => ({ textContent: JSON.stringify(data) }) });
const fetching = (ok, answer, status = ok ? 200 : 400) => vi.fn(async () => ({ ok, status, json: async () => answer }));
const frappeWith = (token = "token-1") => ({ csrf_token: token, msgprint: vi.fn() });
const messagesOf = (...texts) => JSON.stringify(texts.map((message) => JSON.stringify({ message })));

// The website page's `frappe` and `fetch`, as the call reads them when it goes out.
function onPage(frappe, fetcher) {
	vi.stubGlobal("frappe", frappe);
	vi.stubGlobal("fetch", fetcher);
	return fetcher;
}

afterEach(() => vi.unstubAllGlobals());

describe("what the page gives the app", () => {
	it("is the person and what the page's Python wrote", () => {
		onPage(frappeWith(), fetching(true, {}));
		const options = pageOptions(page(boot));

		expect(options.user).toBe("dan@example.com");
		expect(options.boot).toEqual(boot);
	});

	it("reads the boot data from the element a page names, for a page that is not Field Service", () => {
		const root = { getElementById: (id) => (id === "contractor-money-boot" ? { textContent: JSON.stringify({ user: "sam@acme.example" }) } : null) };

		onPage(frappeWith(), fetching(true, {}));
		const options = pageOptions(root, "contractor-money-boot");

		expect(options.user).toBe("sam@acme.example");
	});

	it("calls the visit API by its short name, and any other call by its own, as JSON with the page's CSRF token", async () => {
		const fetcher = fetching(true, { message: "answer" });
		onPage(frappeWith(), fetcher);
		const options = pageOptions(page(boot));

		const visit = await options.call("get_visit", { task: "TASK-1", note: undefined });
		const apps = await options.request("frappe.apps.get_apps");

		expect([visit, apps]).toEqual(["answer", "answer"]);
		const [[visitUrl, visitInit], [appsUrl, appsInit]] = fetcher.mock.calls;
		expect(visitUrl).toBe("/api/method/hub_erp.service.phone_visit.get_visit");
		expect(appsUrl).toBe("/api/method/frappe.apps.get_apps");
		expect(visitInit.method).toBe("POST");
		expect(visitInit.headers["X-Frappe-CSRF-Token"]).toBe("token-1");
		expect(visitInit.headers["Content-Type"]).toBe("application/json");
		expect(JSON.parse(visitInit.body)).toEqual({ task: "TASK-1" });
		expect(appsInit.headers["X-Frappe-CSRF-Token"]).toBe("token-1");
		expect(JSON.parse(appsInit.body)).toEqual({});
	});

	// The framework's page writes `frappe.csrf_token` after the page's own scripts, so a call must read it when it goes out, not when the
	// app starts.
	it("sends the token the page has at the moment of the call", async () => {
		const frappe = frappeWith(undefined);
		const fetcher = fetching(true, { message: "answer" });
		onPage(frappe, fetcher);
		const options = pageOptions(page(boot));

		frappe.csrf_token = "token-written-later";
		await options.call("my_visits");

		expect(fetcher.mock.calls[0][1].headers["X-Frappe-CSRF-Token"]).toBe("token-written-later");
	});

	it("calls the contractor API, under the same short names, for a contractor user", async () => {
		const fetcher = fetching(true, { message: "answer" });
		onPage(frappeWith(), fetcher);
		const options = pageOptions(page({ ...boot, is_contractor: true }));

		await options.call("get_visit", { task: "TASK-1" });

		expect(fetcher.mock.calls[0][0]).toBe("/api/method/hub_erp.service.contractors.portal.get_visit");
	});

	// The framework's answer to a call with no valid token, as the site sent it (400, `CSRFTokenError`).
	const csrfRefusal = { exc_type: "CSRFTokenError", exception: "frappe.exceptions.CSRFTokenError: Invalid Request", _server_messages: messagesOf("Invalid Request") };

	// A refusal is a `CallError` (data/call.js) that holds the framework's answer, so a screen reads `exc_type` or the reason.
	it("rejects a call the server answered with 400, so the page can say it failed", async () => {
		onPage(frappeWith(), fetching(false, csrfRefusal, 400));
		const options = pageOptions(page(boot));

		await expect(options.call("my_visits")).rejects.toMatchObject({ answer: csrfRefusal, exc_type: "CSRFTokenError", status: 400 });
	});

	it("rejects when the answer cannot be read, so the page says its general sentence", async () => {
		const unreadable = vi.fn(async () => ({ ok: false, status: 502, json: async () => Promise.reject(new SyntaxError("bad json")) }));
		onPage(frappeWith(), unreadable);
		const options = pageOptions(page(boot));

		await expect(options.call("my_visits")).rejects.toMatchObject({ answer: {}, status: 502 });
	});

	// Every call but a silent one shows the server's reason in the framework's dialog, as the framework's own `frappe.call` does. A silent call is
	// for a screen that says the sentence in place.
	describe("the server's reason", () => {
		const refusal = { exc_type: "CannotAcceptOnline", _server_messages: messagesOf("This job cannot be accepted online. Please call the office.") };
		const ANSWER = "hub_erp.service.contractors.offer_portal.answer_offer";

		it("opens in the framework's dialog for a refused call", async () => {
			const frappe = frappeWith();
			onPage(frappe, fetching(false, refusal, 417));
			const options = pageOptions(page(boot));

			await expect(options.request(ANSWER, { offer: "OFFER-1" })).rejects.toMatchObject({ answer: refusal });

			expect(frappe.msgprint).toHaveBeenCalledWith({ message: "This job cannot be accepted online. Please call the office." });
		});

		it("opens in no dialog of the framework for a silent call, which rejects with the server's answer all the same", async () => {
			const frappe = frappeWith();
			onPage(frappe, fetching(false, refusal, 417));
			const options = pageOptions(page(boot));

			await expect(options.request(ANSWER, { offer: "OFFER-1" }, { silent: true })).rejects.toMatchObject({ answer: refusal });

			expect(frappe.msgprint).not.toHaveBeenCalled();
		});
	});
});

describe("posting a file", () => {
	const frappe = { call: vi.fn(), csrf_token: "token-1" };
	const file = new File(["bytes"], "belt.jpg", { type: "image/jpeg" });
	const answered = (ok, answer, statusText = "") => vi.fn(async () => ({ ok, statusText, json: async () => answer }));

	it("sends the file and the other fields to the contractor API's call with the page's CSRF token, and returns the answer", async () => {
		const fetcher = answered(true, { message: { photos: [] } });
		onPage(frappe, fetcher);
		const options = pageOptions(page({ ...boot, is_contractor: true }));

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
		onPage(frappe, answered(false, { _server_messages: reason }));
		const options = pageOptions(page({ ...boot, is_contractor: true }));

		await expect(options.upload("upload_photo", file)).rejects.toThrow("A job has at most 10 photos.");
	});

	it("throws the status text when the server gave no reason", async () => {
		onPage(frappe, answered(false, {}, "Forbidden"));
		const options = pageOptions(page({ ...boot, is_contractor: true }));

		await expect(options.upload("upload_photo", file)).rejects.toThrow("Forbidden");
	});
});

describe("the reason of a refused call", () => {
	it("joins the messages the framework sends", () => {
		const messages = JSON.stringify([JSON.stringify({ message: "One." }), JSON.stringify({ message: "Two." })]);

		expect(serverReason({ _server_messages: messages })).toBe("One. Two.");
	});

	it("is empty when there are none, or they cannot be read", () => {
		expect(serverReason({})).toBe("");
		expect(serverReason({ _server_messages: "not json" })).toBe("");
	});
});
