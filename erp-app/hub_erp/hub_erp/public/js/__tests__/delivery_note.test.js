import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function refreshed(items) {
	const service = { show_case_path: vi.fn() };
	const { form_handlers } = runDeskScript("delivery_note.js", { globals: { hub_erp: { service } } });
	const frm = { doc: { items } };
	form_handlers["Delivery Note"].refresh(frm);
	return { frm, service };
}

// A Pickup point's pick sheet waits for hand-over: the button submits it through the server (shipping/actions.py).
describe("the Hand over button of a pick sheet that waits for hand-over", () => {
	function open_note(doc, { dirty = false } = {}) {
		const calls = [];
		const button = { addClass: vi.fn() };
		const frappe = {
			call: vi.fn((args) => {
				calls.push(args);
				return Promise.resolve({ message: {} });
			}),
			show_alert: vi.fn(),
		};
		const { form_handlers } = runDeskScript("delivery_note.js", { frappe, globals: { hub_erp: {} } });
		const frm = {
			doc: { name: "MAT-DN-1", docstatus: 0, items: [], ...doc },
			is_new: () => false,
			is_dirty: () => dirty,
			save: vi.fn(() => Promise.resolve()),
			reload_doc: vi.fn(() => Promise.resolve()),
			add_custom_button: vi.fn(() => button),
		};
		form_handlers["Delivery Note"].refresh(frm);
		return { frm, calls, frappe };
	}

	it("is on a draft that waits for hand-over and submits that note", async () => {
		const { frm, calls, frappe } = open_note({ ship_queue_hand_over: 1 });
		const [label, click] = frm.add_custom_button.mock.calls[0];
		expect(label).toBe("Hand over");
		await click();
		expect(calls[0]).toMatchObject({ method: "hub_erp.shipping.actions.hand_over_note", args: { name: "MAT-DN-1" } });
		expect(frappe.show_alert).toHaveBeenCalledWith({ message: "Handed over.", indicator: "green" });
		expect(frm.reload_doc).toHaveBeenCalled();
	});

	it("saves a form with changes first, because the server submits the note as saved", async () => {
		const { frm } = open_note({ ship_queue_hand_over: 1 }, { dirty: true });
		await frm.add_custom_button.mock.calls[0][1]();
		expect(frm.save).toHaveBeenCalled();
	});

	it.each([
		["a note made any other way", { ship_queue_hand_over: 0 }],
		["a submitted note", { ship_queue_hand_over: 1, docstatus: 1 }],
	])("is not on %s", (_name, doc) => {
		expect(open_note(doc).frm.add_custom_button).not.toHaveBeenCalled();
	});
});

describe("the Delivery Note of a Warranty Claim's part", () => {
	it("shows the case path bar", () => {
		const { frm, service } = refreshed([{ item_code: "BELT", warranty_claim_part: "abc123" }]);
		expect(service.show_case_path).toHaveBeenCalledWith(frm);
	});

	it("is left as ERPNext has it when no line came from a claim", () => {
		expect(refreshed([{ item_code: "BELT", warranty_claim_part: null }]).service.show_case_path).not.toHaveBeenCalled();
		expect(refreshed([]).service.show_case_path).not.toHaveBeenCalled();
	});
});
