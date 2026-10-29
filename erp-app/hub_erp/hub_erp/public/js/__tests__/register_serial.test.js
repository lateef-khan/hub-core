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

describe("the coverage line under the Register form", () => {
	const html = (answer) => load().coverage_preview_html(answer);
	// The sentence of a model with many components, as the end-to-end test saw it.
	const LONG =
		"Parts covered until 10-17-2036. Labor covered until 10-19-2028. Cosmetic / wear covered until 04-20-2027. Motor: lifetime.";

	it("is plain text that wraps, green when the coverage covers a component", () => {
		expect(html({ covered: true, line: LONG })).toBe(
			`<div class="text-success" style="white-space: normal; overflow-wrap: anywhere">${LONG}</div>`
		);
	});

	it("is grey when it covers nothing", () => {
		expect(html({ covered: false, line: "Parts not covered. Labor not covered." })).toBe(
			'<div class="text-muted" style="white-space: normal; overflow-wrap: anywhere">Parts not covered. Labor not covered.</div>'
		);
	});

	it("shows a component name as text, not as markup", () => {
		expect(html({ covered: true, line: "<b>Deck</b>: lifetime." })).toContain("&lt;b&gt;Deck&lt;/b&gt;: lifetime.");
	});
});
