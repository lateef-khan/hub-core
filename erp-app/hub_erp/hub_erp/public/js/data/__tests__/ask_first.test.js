// License: MIT
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { askFirst } from "../ask_first.js";
import { sharedClient } from "../store.js";

const STORE = Symbol.for("hub_erp.data.store");
const MAKE = "hub_erp.shipping.actions.make_pick_sheets";
const PACKERS = "acme_custom.shipping.packers.packer_options";

// Desk with the boot's questions, `frappe.call` answering `answers[method]`, and a Dialog that records what it was given.
// `dialogs` holds each box shown; `answer(values)` presses its button, `close()` closes it.
function fakeDesk(questions, answers = {}) {
	const dialogs = [];
	class Dialog {
		constructor(opts) {
			this.opts = opts;
			dialogs.push(this);
		}

		show() {
			this.shown = true;
		}

		hide() {
			this.shown = false;
			this.onhide?.();
		}

		answer(values) {
			this.opts.primary_action(values);
		}

		close() {
			this.hide();
		}
	}

	const frappe = {
		boot: { hub_erp_ask_first: questions },
		request: { call: vi.fn() },
		call: vi.fn((opts) => {
			queueMicrotask(() => opts.callback({ message: answers[opts.method]?.(opts.args) }));
			return { fail: vi.fn() };
		}),
		ui: { Dialog },
	};
	return { frappe, dialogs };
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

const callsTo = (frappe, method) => frappe.call.mock.calls.map(([opts]) => opts).filter((opts) => opts.method === method);

beforeEach(() => {
	delete globalThis[STORE];
	vi.stubGlobal("__", (text) => text);
});

afterEach(() => {
	sharedClient().clear();
	delete globalThis[STORE];
	vi.unstubAllGlobals();
});

describe("askFirst", () => {
	it("runs an action with no questions at once, as act does", async () => {
		const { frappe, dialogs } = fakeDesk({}, { [MAKE]: () => ({ delivery_notes: ["DN-1"] }) });
		vi.stubGlobal("frappe", frappe);

		const answer = await askFirst("make_pick_sheets", MAKE, { orders: ["SO-1"] }, { clears: ["Sales Order"], freeze: true });

		expect(answer).toEqual({ delivery_notes: ["DN-1"] });
		expect(dialogs).toHaveLength(0);
		expect(callsTo(frappe, MAKE)[0]).toEqual(expect.objectContaining({ args: { orders: ["SO-1"] }, freeze: true }));
	});

	it("asks the action's questions, with the options the company's method gives, and runs it with the answers", async () => {
		const { frappe, dialogs } = fakeDesk(
			{
				make_pick_sheets: [
					{ fieldname: "packer", label: "Picked By", fieldtype: "Select", options_method: PACKERS, reqd: 1 },
				],
			},
			{
				[PACKERS]: () => [{ value: "EMP-1", label: "Ann Lee" }, "EMP-2"],
				[MAKE]: () => ({ delivery_notes: ["DN-1"] }),
			}
		);
		vi.stubGlobal("frappe", frappe);

		const running = askFirst("make_pick_sheets", MAKE, { orders: ["SO-1"], point: null }, { clears: ["Sales Order"], title: "Print pick sheets" });
		await settle();

		expect(dialogs).toHaveLength(1);
		expect(dialogs[0].shown).toBe(true);
		expect(dialogs[0].opts.title).toBe("Print pick sheets");
		expect(dialogs[0].opts.primary_action_label).toBe("Print pick sheets");
		expect(dialogs[0].opts.fields).toEqual([
			{
				fieldname: "packer",
				label: "Picked By",
				fieldtype: "Select",
				reqd: 1,
				options: [
					{ value: "", label: "" },
					{ value: "EMP-1", label: "Ann Lee" },
					{ value: "EMP-2", label: "EMP-2" },
				],
			},
		]);
		expect(callsTo(frappe, PACKERS)[0].args).toEqual({ action: "make_pick_sheets" });
		expect(callsTo(frappe, MAKE)).toHaveLength(0);

		dialogs[0].answer({ packer: "EMP-1" });

		await expect(running).resolves.toEqual({ delivery_notes: ["DN-1"] });
		expect(dialogs[0].shown).toBe(false);
		expect(callsTo(frappe, MAKE)[0].args).toEqual({ orders: ["SO-1"], point: null, answers: { packer: "EMP-1" } });
	});

	it("limits a Link question to the filters the company's method gives", async () => {
		const { frappe, dialogs } = fakeDesk(
			{ make_pick_sheets: [{ fieldname: "packer", fieldtype: "Link", options: "Employee", options_method: PACKERS }] },
			{ [PACKERS]: () => ({ department: "Warehouse - AM", status: "Active" }) }
		);
		vi.stubGlobal("frappe", frappe);

		askFirst("make_pick_sheets", MAKE, {}, { clears: [] });
		await settle();

		const [field] = dialogs[0].opts.fields;
		expect(field.options).toBe("Employee");
		expect(field.get_query()).toEqual({ filters: { department: "Warehouse - AM", status: "Active" } });
	});

	it("runs nothing when the box is closed", async () => {
		const { frappe, dialogs } = fakeDesk({ make_pick_sheets: [{ fieldname: "packer", fieldtype: "Data", reqd: 1 }] });
		vi.stubGlobal("frappe", frappe);

		const running = askFirst("make_pick_sheets", MAKE, { orders: ["SO-1"] }, { clears: ["Sales Order"] });
		await settle();
		dialogs[0].close();

		await expect(running).resolves.toBeUndefined();
		expect(callsTo(frappe, MAKE)).toHaveLength(0);
	});

	it("keeps the box open, and runs nothing, while a required question has no answer", async () => {
		const { frappe, dialogs } = fakeDesk(
			{ make_pick_sheets: [{ fieldname: "packer", fieldtype: "Data", reqd: 1 }] },
			{ [MAKE]: () => ({ delivery_notes: [] }) }
		);
		vi.stubGlobal("frappe", frappe);

		const running = askFirst("make_pick_sheets", MAKE, {}, { clears: [] });
		await settle();
		dialogs[0].answer({ packer: "  " });
		await settle();

		expect(dialogs[0].shown).toBe(true);
		expect(callsTo(frappe, MAKE)).toHaveLength(0);

		dialogs[0].answer({ packer: "Ann" });
		await expect(running).resolves.toEqual({ delivery_notes: [] });
	});
});
