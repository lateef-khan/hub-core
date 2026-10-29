import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

const load = () => runDeskScript("register_serial.js").hub_erp.service;

describe("the arguments of the Register call", () => {
	const values = {
		customer: "Ken Wu",
		serial_no: "T85-KW-0777",
		item_code: "T85",
		bought_on: "2026-05-01",
		dealer: "Fitness Outlet",
		note: "boxed",
	};

	it("carries the four answers and gathers the company's own fields as extra", () => {
		const extra = [{ fieldname: "dealer" }, { fieldname: "note" }];
		expect(load().register_args(values, extra)).toEqual({
			customer: "Ken Wu",
			serial_no: "T85-KW-0777",
			item_code: "T85",
			bought_on: "2026-05-01",
			extra: { dealer: "Fitness Outlet", note: "boxed" },
		});
	});

	it("carries the uploaded proof of purchase", () => {
		expect(load().register_args({ ...values, proof_of_purchase: "/private/files/receipt.pdf" }, []).proof_of_purchase).toBe(
			"/private/files/receipt.pdf",
		);
	});

	it("has an empty extra when the site adds no field", () => {
		expect(load().register_args(values, []).extra).toEqual({});
	});
});

describe("a company's own field in the dialog", () => {
	it("keeps what the dialog needs and nothing else", () => {
		const field = { fieldname: "dealer", label: "Dealer", fieldtype: "Link", options: "Supplier", reqd: 1, idx: 7, hidden: 0 };
		expect(load().extra_dialog_field(field)).toEqual({
			fieldname: "dealer",
			label: "Dealer",
			fieldtype: "Link",
			options: "Supplier",
			reqd: 1,
		});
	});
});

describe("the Item after the serial changed", () => {
	const item_for_serial = (current, filled, found) => load().item_for_serial(current, filled, found);

	it("fills the Item of a serial that exists", () => {
		expect(item_for_serial("", null, "T85")).toEqual({ next: "T85", filled: "T85" });
	});

	it("puts the existing serial's Item over one the person picked", () => {
		expect(item_for_serial("F80", null, "T85")).toEqual({ next: "T85", filled: "T85" });
	});

	it("keeps an Item the person picked that matches the existing serial, as theirs", () => {
		expect(item_for_serial("T85", null, "T85")).toEqual({ next: "T85", filled: null });
	});

	it("keeps the Item it filled when the next serial has the same Item", () => {
		expect(item_for_serial("T85", "T85", "T85")).toEqual({ next: "T85", filled: "T85" });
	});

	it("clears the Item it filled when the serial is new", () => {
		expect(item_for_serial("T85", "T85", null)).toEqual({ next: "", filled: null });
	});

	it("keeps the Item the person picked when the serial is new", () => {
		expect(item_for_serial("F80", null, null)).toEqual({ next: "F80", filled: null });
	});

	it("leaves an empty Item empty when the serial is new", () => {
		expect(item_for_serial("", null, null)).toEqual({ next: "", filled: null });
	});
});
