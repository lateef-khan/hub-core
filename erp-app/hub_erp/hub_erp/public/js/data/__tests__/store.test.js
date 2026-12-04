// License: MIT
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CHANGE_WAIT_MS } from "../changes.js";
import { doctypeOf, keyOf } from "../keys.js";
import { act, clear, read, sharedClient } from "../store.js";

const STORE = Symbol.for("hub_erp.data.store");

// Desk's `frappe.call` answering `answers[method]`, and the framework's realtime client over a socket.io socket: `emit` sends a
// message to the page. As in socket.io, `off(event)` with no handler drops every handler of that event.
function fakeFrappe(answers) {
	const handlers = {};
	const anyHandlers = [];
	const socket = {
		onAny: vi.fn((handler) => anyHandlers.push(handler)),
		offAny: vi.fn((handler) => anyHandlers.splice(anyHandlers.indexOf(handler), 1)),
	};
	const frappe = {
		request: { call: vi.fn() },
		call: vi.fn((opts) => {
			queueMicrotask(() => opts.callback({ message: answers[opts.method](opts.args) }));
			return { fail: vi.fn() };
		}),
		realtime: {
			socket,
			on: vi.fn((event, handler) => (handlers[event] = [...(handlers[event] ?? []), handler])),
			off: vi.fn((event, handler) => {
				handlers[event] = handler ? (handlers[event] ?? []).filter((h) => h !== handler) : [];
			}),
			doctype_subscribe: vi.fn(),
		},
	};
	const emit = (event, data) => {
		(handlers[event] ?? []).forEach((handler) => handler(data));
		anyHandlers.forEach((handler) => handler(event, data));
	};
	return { frappe, emit };
}

beforeEach(() => {
	delete globalThis[STORE];
});

afterEach(() => {
	sharedClient().clear();
	delete globalThis[STORE];
	vi.unstubAllGlobals();
	vi.useRealTimers();
});

describe("keyOf", () => {
	it("starts a key with a DocType or a hub: name", () => {
		expect(keyOf("Sales Order", "hub_erp.x", { a: 1 })).toEqual(["Sales Order", "hub_erp.x", { a: 1 }]);
		expect(keyOf("hub:boot", "hub_erp.y")).toEqual(["hub:boot", "hub_erp.y"]);
	});

	it("refuses a key that starts with anything else", () => {
		expect(() => keyOf("item-explorer", "page")).toThrow(/DocType or a "hub:" name/);
		expect(() => keyOf("hub_erp.item_explorer.api.get_page")).toThrow();
		expect(() => keyOf(undefined)).toThrow();
		expect(() => keyOf(["Item"])).toThrow();
	});

	it("tells the DocType of a key, and none for a hub: name", () => {
		expect(doctypeOf(["Serial No", "m"])).toBe("Serial No");
		expect(doctypeOf(["hub:boot", "m"])).toBeNull();
	});
});

describe("one store for the page", () => {
	it("is the same store for every tool on the page", () => {
		expect(sharedClient()).toBe(sharedClient());
	});

	it("two reads of the same key at once make one call", async () => {
		const { frappe } = fakeFrappe({ "hub_erp.coverage": () => "Covered" });
		vi.stubGlobal("frappe", frappe);

		const [first, second] = await Promise.all([
			read("Serial No", "hub_erp.coverage", { serial_no: "SN-1" }),
			read("Serial No", "hub_erp.coverage", { serial_no: "SN-1" }),
		]);

		expect([first, second]).toEqual(["Covered", "Covered"]);
		expect(frappe.call).toHaveBeenCalledTimes(1);
	});

	it("a read that names a staleTime is answered from the store within it", async () => {
		const { frappe } = fakeFrappe({ "hub_erp.columns": () => ["a"] });
		vi.stubGlobal("frappe", frappe);

		await read("hub:columns", "hub_erp.columns", {}, { staleTime: 60_000 });
		await read("hub:columns", "hub_erp.columns", {}, { staleTime: 60_000 });

		expect(frappe.call).toHaveBeenCalledTimes(1);
	});
});

describe("act", () => {
	it("marks the kept answers of the DocTypes it clears as old, and only those", async () => {
		const { frappe } = fakeFrappe({ "hub_erp.coverage": () => "Covered", "hub_erp.offers": () => [], "hub_erp.register": () => "SN-2" });
		vi.stubGlobal("frappe", frappe);
		await read("Serial No", "hub_erp.coverage", { serial_no: "SN-1" }, { staleTime: 60_000 });
		await read("Task", "hub_erp.offers", {}, { staleTime: 60_000 });

		await expect(act("hub_erp.register", { serial_no: "SN-2" }, { clears: ["Serial No"] })).resolves.toBe("SN-2");

		const store = sharedClient();
		expect(store.getQueryState(keyOf("Serial No", "hub_erp.coverage", { serial_no: "SN-1" })).isInvalidated).toBe(true);
		expect(store.getQueryState(keyOf("Task", "hub_erp.offers", {})).isInvalidated).toBe(false);
	});

	it("needs the list of DocTypes it changes", async () => {
		await expect(act("hub_erp.register", {})).rejects.toThrow(/needs `clears`/);
	});

	it("clears nothing when the call is refused", async () => {
		const frappe = {
			request: { call: vi.fn() },
			call: vi.fn((opts) => {
				queueMicrotask(() => (opts.method === "hub_erp.coverage" ? opts.callback({ message: "Covered" }) : opts.error({})));
				return { fail: vi.fn() };
			}),
		};
		vi.stubGlobal("frappe", frappe);
		await read("Serial No", "hub_erp.coverage", {}, { staleTime: 60_000 });

		await expect(act("hub_erp.register", {}, { clears: ["Serial No"] })).rejects.toBeTruthy();
		expect(sharedClient().getQueryState(keyOf("Serial No", "hub_erp.coverage", {})).isInvalidated).toBe(false);
	});

	it("clear(doctype) marks that DocType's answers old", async () => {
		const { frappe } = fakeFrappe({ "hub_erp.coverage": () => "Covered" });
		vi.stubGlobal("frappe", frappe);
		await read("Serial No", "hub_erp.coverage", {}, { staleTime: 60_000 });

		await clear("Serial No");

		expect(sharedClient().getQueryState(keyOf("Serial No", "hub_erp.coverage", {})).isInvalidated).toBe(true);
	});
});

describe("The framework's change messages", () => {
	it("joins the room of a DocType once, when its first answer is kept", async () => {
		const { frappe } = fakeFrappe({ "hub_erp.a": () => 1, "hub_erp.b": () => 2, "hub_erp.c": () => 3 });
		vi.stubGlobal("frappe", frappe);

		await read("Item", "hub_erp.a");
		await read("Item", "hub_erp.b");
		await read("hub:boot", "hub_erp.c");

		expect(frappe.realtime.doctype_subscribe.mock.calls).toEqual([["Item"]]);
	});

	it("a list_update clears that DocType's answers after the burst wait, and not another's", async () => {
		const { frappe, emit } = fakeFrappe({ "hub_erp.rows": () => [], "hub_erp.offers": () => [] });
		vi.stubGlobal("frappe", frappe);
		await read("Item", "hub_erp.rows", {}, { staleTime: 60_000 });
		await read("Task", "hub_erp.offers", {}, { staleTime: 60_000 });
		vi.useFakeTimers();

		emit("list_update", { doctype: "Item", name: "BOLT-1", user: "a@example.com" });
		const store = sharedClient();
		expect(store.getQueryState(keyOf("Item", "hub_erp.rows", {})).isInvalidated).toBe(false);
		vi.advanceTimersByTime(CHANGE_WAIT_MS);

		expect(store.getQueryState(keyOf("Item", "hub_erp.rows", {})).isInvalidated).toBe(true);
		expect(store.getQueryState(keyOf("Task", "hub_erp.offers", {})).isInvalidated).toBe(false);
	});

	it("still clears after the framework's list view drops every list_update handler", async () => {
		const { frappe, emit } = fakeFrappe({ "hub_erp.rows": () => [] });
		vi.stubGlobal("frappe", frappe);
		await read("Item", "hub_erp.rows", {}, { staleTime: 60_000 });
		frappe.realtime.off("list_update");
		vi.useFakeTimers();

		emit("list_update", { doctype: "Item", name: "BOLT-1" });
		vi.advanceTimersByTime(CHANGE_WAIT_MS);

		expect(sharedClient().getQueryState(keyOf("Item", "hub_erp.rows", {})).isInvalidated).toBe(true);
	});

	it("ignores a list_update for a DocType with nothing kept", async () => {
		const { frappe, emit } = fakeFrappe({ "hub_erp.rows": () => [] });
		vi.stubGlobal("frappe", frappe);
		await read("Item", "hub_erp.rows", {}, { staleTime: 60_000 });
		const invalidate = vi.spyOn(sharedClient(), "invalidateQueries");
		vi.useFakeTimers();

		emit("list_update", { doctype: "Customer", name: "C-1" });
		vi.advanceTimersByTime(CHANGE_WAIT_MS);

		expect(invalidate).not.toHaveBeenCalled();
	});

	it("joins no room on a page with no realtime (a website page)", async () => {
		const { frappe } = fakeFrappe({ "hub_erp.rows": () => [] });
		delete frappe.realtime;
		vi.stubGlobal("frappe", frappe);

		await expect(read("Item", "hub_erp.rows")).resolves.toEqual([]);
	});
});
