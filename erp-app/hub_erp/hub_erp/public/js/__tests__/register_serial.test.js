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

	it("carries the Use when the dialog asked it", () => {
		expect(load().register_args({ ...values, use: "Commercial" }, []).use).toBe("Commercial");
	});
});

describe("the Use field for the Item picked", () => {
	const use_for_item = (uses, current) => load().use_for_item(uses, current);

	it("asks when the Item's terms name two uses or more", () => {
		expect(use_for_item(["Residential", "Commercial"], "")).toEqual({ asks: true, next: "" });
	});

	it("keeps a Use picked that the new Item has too", () => {
		expect(use_for_item(["Residential", "Commercial"], "Commercial")).toEqual({ asks: true, next: "Commercial" });
	});

	it("clears a Use the new Item does not have", () => {
		expect(use_for_item(["Residential", "Light commercial"], "Commercial")).toEqual({ asks: true, next: "" });
	});

	it("does not ask, and clears the Use, for an Item with one use or none", () => {
		expect(use_for_item(["Residential"], "Residential")).toEqual({ asks: false, next: "" });
		expect(use_for_item([], "Commercial")).toEqual({ asks: false, next: "" });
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

describe("the pills under the form", () => {
	// Desk's own `__` puts the values in the {0} places.
	const fill = (text, values = []) => text.replace(/\{(\d)\}/g, (_, index) => values[index]);
	const pills = (answer) => runDeskScript("register_serial.js", { globals: { __: fill } }).hub_erp.service.preview_pills(answer);
	const answer = { line: "Parts covered until 05-01-2027.", covered: true };

	it("is the coverage alone for a serial that is new", () => {
		expect(pills({ ...answer, sold_through: null, shipped_on: null, warning: null })).toEqual([
			{ text: "Parts covered until 05-01-2027.", indicator: "green" },
		]);
	});

	it("says a model with no coverage in gray", () => {
		expect(pills({ line: "Not covered.", covered: false })).toEqual([
			{ text: "Not covered.", indicator: "gray" },
		]);
	});

	it("adds who sold the serial and when it shipped, the day in the user's format", () => {
		expect(pills({ ...answer, sold_through: "Fitness Outlet", shipped_on: "2026-03-02", warning: null })).toEqual([
			{ text: "Parts covered until 05-01-2027.", indicator: "green" },
			{ text: "Sold through Fitness Outlet", indicator: "blue" },
			{ text: "Shipped on 03-02-2026", indicator: "gray" },
		]);
	});

	it("ends with the warning when the day bought is before the ship day", () => {
		const warning = "Bought on is before the day this unit shipped, 03-02-2026. Check the date.";
		const last = pills({ ...answer, sold_through: null, shipped_on: "2026-03-02", warning }).at(-1);
		expect(last).toEqual({ text: warning, indicator: "orange" });
	});
});
