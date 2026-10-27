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
