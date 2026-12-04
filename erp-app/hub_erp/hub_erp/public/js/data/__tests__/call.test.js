// License: MIT
import { afterEach, describe, expect, it, vi } from "vitest";

import { CallError, call } from "../call.js";

afterEach(() => vi.unstubAllGlobals());

// Desk's `frappe.call`: it calls `callback` or `error` as the answer comes, and gives back a request that can be stopped.
function deskFrappe(answer) {
	const request = { abort: vi.fn(), fail: vi.fn() };
	const frappe = {
		request: { call: vi.fn() },
		call: vi.fn((opts) => {
			if (answer) queueMicrotask(() => answer(opts));
			return request;
		}),
	};
	return { frappe, request };
}

function jsonResponse(status, body) {
	return { ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body) };
}

describe("call on a Desk page", () => {
	it("goes through Desk's frappe.call with Desk's options and gives the answer's message", async () => {
		const { frappe } = deskFrappe((opts) => opts.callback({ message: { name: "ISS-1" } }));
		vi.stubGlobal("frappe", frappe);

		const btn = { jquery: true };
		await expect(call("hub_erp.service.x", { a: 1 }, { freeze: true, btn, freeze_message: "Wait" })).resolves.toEqual({ name: "ISS-1" });
		expect(frappe.call).toHaveBeenCalledWith(
			expect.objectContaining({ method: "hub_erp.service.x", args: { a: 1 }, freeze: true, btn, freeze_message: "Wait" })
		);
	});

	it("rejects with the framework's answer when Desk calls error", async () => {
		const answer = { exc_type: "ValidationError", _server_messages: JSON.stringify([JSON.stringify({ message: "No stock" })]) };
		const { frappe } = deskFrappe((opts) => opts.error(answer));
		vi.stubGlobal("frappe", frappe);

		const error = await call("hub_erp.x").catch((caught) => caught);
		expect(error).toBeInstanceOf(CallError);
		expect(error.exc_type).toBe("ValidationError");
		expect(error.message).toBe("No stock");
	});

	it("stops the request when the signal aborts, and rejects with the signal's reason", async () => {
		const { frappe, request } = deskFrappe();
		vi.stubGlobal("frappe", frappe);

		const stop = new AbortController();
		const pending = call("hub_erp.x", {}, { signal: stop.signal });
		stop.abort("left");

		await expect(pending).rejects.toBe("left");
		expect(request.abort).toHaveBeenCalled();
	});

	it("does not call at all with a signal already aborted", async () => {
		const { frappe } = deskFrappe();
		vi.stubGlobal("frappe", frappe);

		const stop = new AbortController();
		stop.abort("gone");

		await expect(call("hub_erp.x", {}, { signal: stop.signal })).rejects.toBe("gone");
		expect(frappe.call).not.toHaveBeenCalled();
	});
});

describe("call with fetch (a website page, or silent)", () => {
	it("posts the arguments as JSON with the CSRF token, and gives the message", async () => {
		const fetch = vi.fn().mockResolvedValue(jsonResponse(200, { message: [1, 2] }));
		vi.stubGlobal("fetch", fetch);
		vi.stubGlobal("frappe", { csrf_token: "tok", msgprint: vi.fn() });

		await expect(call("hub_erp.shop.cards", { codes: ["A"] })).resolves.toEqual([1, 2]);
		const [url, init] = fetch.mock.calls[0];
		expect(url).toBe("/api/method/hub_erp.shop.cards");
		expect(init.method).toBe("POST");
		expect(JSON.parse(init.body)).toEqual({ codes: ["A"] });
		expect(init.headers["X-Frappe-CSRF-Token"]).toBe("tok");
	});

	it("sends a GET's arguments in the address, a list as JSON", async () => {
		const fetch = vi.fn().mockResolvedValue(jsonResponse(200, { message: "ok" }));
		vi.stubGlobal("fetch", fetch);
		vi.stubGlobal("frappe", { csrf_token: "tok" });

		await call("hub_erp.geo.suggest", { text: "1 Main St", near: [1, 2] }, { type: "GET" });
		const [url, init] = fetch.mock.calls[0];
		expect(url).toBe("/api/method/hub_erp.geo.suggest?text=1+Main+St&near=%5B1%2C2%5D");
		expect(init.method).toBe("GET");
		expect(init.body).toBeUndefined();
	});

	it("shows the server's messages and rejects on a refusal", async () => {
		const answer = { exc_type: "PermissionError", _server_messages: JSON.stringify([JSON.stringify({ message: "Not yours" })]) };
		vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(403, answer)));
		const msgprint = vi.fn();
		vi.stubGlobal("frappe", { msgprint });

		const error = await call("hub_erp.x").catch((caught) => caught);
		expect(error).toBeInstanceOf(CallError);
		expect(error.status).toBe(403);
		expect(error.message).toBe("Not yours");
		expect(msgprint).toHaveBeenCalledWith({ message: "Not yours" });
	});

	it("a silent call on Desk goes through fetch and shows no message", async () => {
		const { frappe } = deskFrappe();
		frappe.msgprint = vi.fn();
		vi.stubGlobal("frappe", frappe);
		vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(429, { _server_messages: JSON.stringify(['{"message":"Slow down"}']) })));

		await expect(call("hub_erp.x", {}, { silent: true })).rejects.toMatchObject({ status: 429, message: "Slow down" });
		expect(frappe.call).not.toHaveBeenCalled();
		expect(frappe.msgprint).not.toHaveBeenCalled();
	});

	it("disables the button while the call runs", async () => {
		let release;
		vi.stubGlobal("fetch", vi.fn(() => new Promise((resolve) => (release = resolve))));
		vi.stubGlobal("frappe", {});
		const btn = { disabled: false };

		const pending = call("hub_erp.x", {}, { btn });
		expect(btn.disabled).toBe(true);
		release(jsonResponse(200, { message: 1 }));
		await pending;
		expect(btn.disabled).toBe(false);
	});
});
