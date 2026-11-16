import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function load({ answer, result = { outcome: "deleted", stock_entry: "STE-1" } } = {}) {
	const prompt = vi.fn((_fields, callback) => callback(answer));
	const { form_handlers, frappe, server } = runDeskScript("delivery_note_short.js", {
		server: vi.fn(() => Promise.resolve(result)),
		globals: {
			flt: (value) => Number(value || 0),
			__: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]),
		},
		frappe: {
			prompt,
			get_doc: (_doctype, name) => row_by_name[name],
			set_route: vi.fn(),
			show_alert: vi.fn(),
			utils: { get_form_link: (_doctype, name) => name, escape_html: (text) => text },
			msgprint: vi.fn(),
		},
	});
	return { handlers: form_handlers, prompt, frappe, server };
}

let row_by_name = {};

function line(stock_qty, scanned_qty, more = {}) {
	const row = { doctype: "Delivery Note Item", name: "DNI-1", item_code: "BOLT", stock_qty, scanned_qty, ...more };
	row_by_name = { "DNI-1": row };
	return row;
}

function form(doc = {}, { dirty = false } = {}) {
	return {
		doc: { name: "DN-1", docstatus: 0, ship_queue_scan: 1, ...doc },
		is_dirty: () => dirty,
		save: vi.fn(() => Promise.resolve()),
		reload_doc: vi.fn(),
		fields_dict: { items: { grid: { set_column_disp: vi.fn() } } },
	};
}

describe("the Short button on a line of a pick sheet", () => {
	it("asks for the short quantity, defaulting to what is not scanned, in one dialog, and sends it", async () => {
		const { handlers, prompt, frappe, server } = load({ answer: { qty: 1 } });
		line(3, 1);
		await handlers["Delivery Note Item"].ship_queue_short(form(), "Delivery Note Item", "DNI-1");
		const [fields] = prompt.mock.calls[0];
		expect(fields.find((field) => field.fieldname === "qty").default).toBe(2);
		expect(prompt).toHaveBeenCalledTimes(1);
		expect(server).toHaveBeenCalledWith("hub_erp.shipping.short.mark_short", {
			delivery_note: "DN-1",
			line: "DNI-1",
			qty: 1,
		});
	});

	it("leaves the list when the note was deleted, and tells where the Stock Entry is", async () => {
		const { handlers, frappe, server } = load({ answer: { qty: 2 } });
		line(3, 1);
		await handlers["Delivery Note Item"].ship_queue_short(form(), "Delivery Note Item", "DNI-1");
		expect(frappe.set_route).toHaveBeenCalledWith("List", "Delivery Note");
		expect(frappe.show_alert.mock.calls[0][0].message).toContain("STE-1");
	});

	it("reloads the note when it was cut down and not deleted", async () => {
		const { handlers, frappe, server } = load({ answer: { qty: 2 }, result: { outcome: "reduced", stock_entry: "STE-1" } });
		const frm = form();
		line(3, 1);
		await handlers["Delivery Note Item"].ship_queue_short(frm, "Delivery Note Item", "DNI-1");
		expect(frm.reload_doc).toHaveBeenCalled();
		expect(frappe.set_route).not.toHaveBeenCalled();
	});

	it("saves a changed form first, because the server reads the scanned quantity it was saved with", async () => {
		const { handlers, frappe, server } = load({ answer: { qty: 2 } });
		const frm = form({}, { dirty: true });
		line(3, 1);
		await handlers["Delivery Note Item"].ship_queue_short(frm, "Delivery Note Item", "DNI-1");
		expect(frm.save).toHaveBeenCalled();
		expect(server).toHaveBeenCalled();
	});

	it("says nothing is short, and asks nothing, when the line is fully scanned", async () => {
		const { handlers, prompt, frappe, server } = load({ answer: { qty: 1 } });
		line(3, 3);
		await handlers["Delivery Note Item"].ship_queue_short(form(), "Delivery Note Item", "DNI-1");
		expect(frappe.msgprint).toHaveBeenCalledWith("Nothing is short on BOLT: all 3 are scanned.");
		expect(prompt).not.toHaveBeenCalled();
		expect(server).not.toHaveBeenCalled();
	});

	it("does nothing on a note that is not a draft pick sheet", async () => {
		const { handlers, prompt } = load({ answer: { qty: 1 } });
		line(3, 1);
		await handlers["Delivery Note Item"].ship_queue_short(form({ ship_queue_scan: 0 }), "Delivery Note Item", "DNI-1");
		await handlers["Delivery Note Item"].ship_queue_short(form({ docstatus: 1 }), "Delivery Note Item", "DNI-1");
		expect(prompt).not.toHaveBeenCalled();
	});
});

describe("the Short column", () => {
	it("shows on a draft pick sheet and not on any other note", () => {
		const { handlers } = load();
		const pick_sheet = form();
		handlers["Delivery Note"].refresh(pick_sheet);
		expect(pick_sheet.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("ship_queue_short", true);
		const other = form({ ship_queue_scan: 0 });
		handlers["Delivery Note"].refresh(other);
		expect(other.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("ship_queue_short", false);
	});
});
