import { describe, expect, it, vi } from "vitest";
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

describe("the Register dialog's unit area and coverage view", () => {
	// A fake of the framework's Dialog: values by field, and each HTML field's wrapper.
	function open(answers) {
		const values = { customer: "Jane Alvarez", bought_on: "2026-10-01" };
		// `get(0)` is the field's element; the coverage list goes in the place the view left there.
		const place = { isConnected: true };
		const wrapper = () => ({ html: vi.fn(), empty: vi.fn(), get: () => ({ querySelector: () => place }) });
		const dialog = {
			fields_dict: { unit: { $wrapper: wrapper() }, coverage: { $wrapper: wrapper() } },
			get_values: () => values,
			get_value: (name) => values[name],
			set_value(name, value) {
				values[name] = value;
				const field = dialog.config.fields.find((df) => df.fieldname === name);
				return field.change ? field.change() : undefined;
			},
			set_df_property: vi.fn(),
			show: vi.fn(),
		};
		const Dialog = vi.fn(function (config) {
			dialog.config = config;
			return dialog;
		});
		const server = vi.fn((method) => Promise.resolve(answers[method.split(".").pop()]));
		const { hub_erp } = runDeskScript(["service_coverage.js", "register_serial.js"], {
			server,
			frappe: { ui: { Dialog }, require: vi.fn(() => Promise.resolve()), datetime: { get_today: () => "2026-10-29", str_to_user: (iso) => iso } },
		});
		hub_erp.coverage_list = { mount: vi.fn(() => ({ destroy: vi.fn() })) };
		hub_erp.service.register_serial({ customer: "Jane Alvarez" });
		return { dialog, values, server, place, service: hub_erp.service, list: hub_erp.coverage_list };
	}
	const VIEW = { status: "covered", covered: 1, total: 1, rows: [{ component: "Parts", covered_until: "2027-10-01", covered: 1, lifetime: 0 }] };

	it("puts the unit area between Item and Use, and the coverage view below the form", async () => {
		const { dialog } = open({ extra_fields: [] });
		await vi.waitFor(() => expect(dialog.config).toBeDefined());
		const order = dialog.config.fields.map((df) => df.fieldname || df.fieldtype);
		expect(order.slice(order.indexOf("item_code"), order.indexOf("use") + 1)).toEqual(["item_code", "unit", "use"]);
		expect(order.slice(-2)).toEqual(["Section Break", "coverage"]);
	});

	it("draws the unit area as soon as the serial is known, and the coverage waits for the Use", async () => {
		const { dialog, values, place, list } = open({ extra_fields: [], item_of_serial: "T85", uses_of: ["Home", "Business"], preview: { view: VIEW } });
		await vi.waitFor(() => expect(dialog.config).toBeDefined());
		values.serial_no = "T85-JA-0001";
		dialog.set_value("serial_no", "T85-JA-0001");
		await vi.waitFor(() => expect(dialog.set_df_property).toHaveBeenCalledWith("use", "hidden", 0));
		expect(dialog.fields_dict.unit.$wrapper.html).toHaveBeenCalled();
		expect(dialog.fields_dict.coverage.$wrapper.empty).toHaveBeenCalled();

		dialog.set_value("use", "Home");
		await vi.waitFor(() => expect(dialog.fields_dict.coverage.$wrapper.html).toHaveBeenCalled());
		expect(dialog.fields_dict.coverage.$wrapper.html.mock.calls[0][0]).toContain('<span class="indicator green">Covered</span>');
		await vi.waitFor(() => expect(list.mount).toHaveBeenCalledWith(place, VIEW.rows, expect.anything()));
	});

	it("draws who sold the serial and when it shipped as soon as the serial is typed, before the Use is picked", async () => {
		const notes = {
			facts: [
				{ label: "Sold through", value: "Fitness Outlet" },
				{ label: "Shipped on", value: "03-02-2026" },
			],
			warnings: [],
		};
		const { dialog, values, server } = open({ extra_fields: [], item_of_serial: "T85", uses_of: ["Home", "Business"], unit_notes: notes });
		await vi.waitFor(() => expect(dialog.config).toBeDefined());
		values.serial_no = "SR-1";
		dialog.set_value("serial_no", "SR-1");
		await vi.waitFor(() =>
			expect(dialog.fields_dict.unit.$wrapper.html).toHaveBeenCalledWith(
				'<div class="hub-unit-facts">' +
					'<div class="hub-unit-fact"><span class="text-muted">Sold through</span> Fitness Outlet</div>' +
					'<div class="hub-unit-fact"><span class="text-muted">Shipped on</span> 03-02-2026</div>' +
					"</div>"
			)
		);
		expect(server).toHaveBeenCalledWith("hub_erp.service.registration.unit_notes", { serial_no: "SR-1", bought_on: "2026-10-01" });
		expect(dialog.fields_dict.coverage.$wrapper.html).not.toHaveBeenCalled();
	});

	it("asks for the unit notes again when Bought on changes, so the warning follows the day", async () => {
		const warning = "Bought on is before the day this unit shipped, 03-02-2026. Check the date.";
		const { dialog, values, server } = open({ extra_fields: [], unit_notes: { facts: [], warnings: [warning] } });
		await vi.waitFor(() => expect(dialog.config).toBeDefined());
		values.serial_no = "SR-1";
		dialog.set_value("bought_on", "2026-02-01");
		await vi.waitFor(() =>
			expect(dialog.fields_dict.unit.$wrapper.html).toHaveBeenCalledWith(
				`<div class="hub-unit-facts"><div class="alert alert-warning hub-unit-warning">${warning}</div></div>`
			)
		);
		expect(server).toHaveBeenCalledWith("hub_erp.service.registration.unit_notes", { serial_no: "SR-1", bought_on: "2026-02-01" });
	});

	it("drops a late coverage answer for an Item the dialog has moved away from", async () => {
		const { dialog, server } = open({ extra_fields: [] });
		await vi.waitFor(() => expect(dialog.config).toBeDefined());
		let answer_for_a;
		server.mockImplementation((method, args) => {
			const name = method.split(".").pop();
			if (name === "uses_of") return Promise.resolve(args.item_code === "A" ? ["Home"] : ["Home", "Business"]);
			if (name === "preview") return new Promise((resolve) => (answer_for_a = resolve));
			return Promise.resolve();
		});
		dialog.set_value("item_code", "A");
		await vi.waitFor(() => expect(answer_for_a).toBeDefined());

		dialog.set_value("item_code", "B");
		await vi.waitFor(() => expect(dialog.set_df_property).toHaveBeenCalledWith("use", "hidden", 0));
		answer_for_a({ view: VIEW });
		await new Promise((resolve) => setTimeout(resolve));
		expect(dialog.fields_dict.coverage.$wrapper.html).not.toHaveBeenCalled();
	});

	it("draws the facts and warnings it is given in the unit area", async () => {
		const { dialog, service } = open({ extra_fields: [] });
		await vi.waitFor(() => expect(dialog.config).toBeDefined());
		service.show_unit(dialog, { facts: [{ label: "Sold through", value: "Example Dealer" }], warnings: [] });
		expect(dialog.fields_dict.unit.$wrapper.html).toHaveBeenCalledWith(
			'<div class="hub-unit-facts"><div class="hub-unit-fact"><span class="text-muted">Sold through</span> Example Dealer</div></div>'
		);
	});
});
