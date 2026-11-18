import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// state_control.js against a fake of Frappe's Autocomplete control: Frappe's make_control picks the control by field type and
// passes `frm` (a form) or `layout` (a dialog); ControlAutocomplete keeps the list in `_data` (`set_data`) and shows a value as its
// label (`set_formatted_input`). The server answers as state_list/api.py does: `[{value, label}]`, the code and the name, from ISO
// 3166-2 (US-TX Texas, US-NY New York, CA-ON Ontario, DE-BY Bayern).
const LISTS = {
	"United States": [
		{ value: "NY", label: "New York" },
		{ value: "TX", label: "Texas" },
	],
	Canada: [{ value: "ON", label: "Ontario" }],
	Germany: [{ value: "BY", label: "Bayern" }],
};

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

function load({ sysdefaults = { country: "United States" }, docfields = [], with_autocomplete = true, lists = LISTS } = {}) {
	class ControlAutocomplete {
		constructor(opts) {
			Object.assign(this, opts);
			this.value = "";
			this.handlers = {};
			this.make_input();
		}

		make_input() {
			this.typed = "";
			this.shown = "";
			this.input = { blur: vi.fn() };
			this.$input = { on: (name, fn) => (this.handlers[name] ||= []).push(fn), val: () => this.typed };
			this.$wrapper = { get: () => ({ isConnected: true }) };
		}

		get_awesomplete_settings() {
			return { maxItems: 99 };
		}

		refresh_input() {
			this.set_formatted_input(this.value);
		}

		set_data(data) {
			this._data = data;
		}

		set_formatted_input(value) {
			this.shown = this._data?.find((item) => item.value === value)?.label ?? value ?? "";
		}

		set_value(value) {
			this.value = value;
			this.set_formatted_input(value);
			return Promise.resolve();
		}

		get_value() {
			return this.value;
		}
	}

	const stock = vi.fn((opts) => ({ stock: opts }));
	const model_events = {};
	const alerts = [];
	const server = vi.fn(async (_method, args) => lists[args.country] || []);
	const form = { make_control: stock };
	if (with_autocomplete) form.ControlAutocomplete = ControlAutocomplete;
	const { frappe, sandbox } = runDeskScript(["state_control.js"], {
		frappe: {
			ui: { form },
			meta: { get_docfield: (doctype, fieldname) => docfields.includes(`${doctype}/${fieldname}`) },
			model: { on: (doctype, fieldname, fn) => (model_events[`${doctype}/${fieldname}`] ||= []).push(fn) },
			boot: { sysdefaults },
			show_alert: (alert) => alerts.push(alert.message),
		},
		globals: { __: (text, args = []) => text.replace(/\{(\d)\}/g, (_match, index) => args[index]) },
		server,
	});

	return { make: frappe.ui.form.make_control, stock, ControlAutocomplete, model_events, alerts, server, sandbox };
}

const df = (fieldname, extra = {}) => ({ fieldname, fieldtype: "Data", ...extra });
const ADDRESS = ["Address/country", "Address/state"];

function form_of(doctype, doc) {
	return { doctype, doc };
}

describe("state_control", () => {
	beforeEach(() => vi.useFakeTimers({ toFake: ["setTimeout"] }));
	afterEach(() => vi.useRealTimers());

	async function settled() {
		await vi.advanceTimersByTimeAsync(0);
	}

	it("shows the state box of an Address form as the Autocomplete control, and leaves every other box to Frappe", () => {
		const { make, stock, ControlAutocomplete } = load({ docfields: ADDRESS });
		const frm = form_of("Address", { country: "United States" });

		expect(make({ df: df("state"), frm })).toBeInstanceOf(ControlAutocomplete);

		const city = { df: df("city"), frm };
		expect(make(city)).toEqual({ stock: city });
		expect(stock).toHaveBeenCalledWith(city);
	});

	it.each([
		["a filter box outside a form and a dialog", { df: df("state") }],
		["a form with no country field", { df: df("state"), frm: form_of("Token Cache", {}) }],
		["a field that is not Data", { df: df("state", { fieldtype: "Select" }), frm: form_of("Address", {}) }],
		["a Data field with an option such as Phone", { df: df("state", { options: "Phone" }), frm: form_of("Address", {}) }],
	])("leaves %s to Frappe", (_name, opts) => {
		const { make } = load({ docfields: ADDRESS });

		expect(make(opts)).toEqual({ stock: opts });
	});

	it("lists the form's country's states and shows the stored code as the name", async () => {
		const { make, server } = load({ docfields: ADDRESS });
		const control = make({ df: df("state"), frm: form_of("Address", { country: "United States" }) });
		control.value = "TX";

		await settled();

		expect(server).toHaveBeenCalledWith("hub_erp.state_list.api.states", { country: "United States" });
		expect(control._data).toEqual(LISTS["United States"]);
		expect(control.shown).toBe("Texas");
	});

	it.each([
		["Texas", "TX"],
		["texas", "TX"],
		["TX", "TX"],
		["tx", "TX"],
	])("keeps the code of a state typed as %s", async (typed, code) => {
		const { make } = load({ docfields: ADDRESS });
		const control = make({ df: df("state"), frm: form_of("Address", { country: "United States" }) });
		await settled();

		control.typed = typed;

		expect(control.get_input_value()).toBe(code);
		expect(control.validate(control.get_input_value())).toBe(code);
	});

	it("clears a state that is not on the country's list, and says so", async () => {
		const { make, alerts } = load({ docfields: ADDRESS });
		const control = make({ df: df("state"), frm: form_of("Address", { country: "United States" }) });
		await settled();

		expect(control.validate("Bayern")).toBe("");
		expect(alerts).toEqual(["Bayern is not a state or province of United States."]);
	});

	it("asks for the country first when there is none, and moves to the country box", async () => {
		const { make, alerts } = load({ docfields: ADDRESS });
		const country = { set_focus: vi.fn() };
		const control = make({ df: df("state"), frm: form_of("Address", { country: "" }), layout: { fields_dict: { country } } });
		await settled();

		control.handlers.focus.forEach((handler) => handler());

		expect(alerts).toEqual(["Choose the country first."]);
		expect(control.input.blur).toHaveBeenCalled();
		expect(country.set_focus).toHaveBeenCalled();
		expect(control.validate("Texas")).toBe("");
	});

	it("reads the new country's list when the country changes, and clears a state the new list lacks", async () => {
		const { make, model_events } = load({ docfields: ADDRESS });
		const doc = { country: "United States" };
		const control = make({ df: df("state"), frm: form_of("Address", doc) });
		await settled();
		control.set_value("TX");

		doc.country = "Canada";
		model_events["Address/country"].forEach((handler) => handler("country", "Canada", doc));
		await settled();

		expect(control._data).toEqual(LISTS.Canada);
		expect(control.value).toBe("");
	});

	it("reads the other record's list when the form opens another record of the same DocType", async () => {
		const { make } = load({ docfields: ADDRESS });
		const frm = form_of("Address", { country: "United States", state: "TX" });
		const control = make({ df: df("state"), frm });
		await settled();

		frm.doc = { country: "Canada", state: "ON" };
		control.value = "ON";
		control.refresh_input();
		await settled();

		expect(control._data).toEqual(LISTS.Canada);
		expect(control.shown).toBe("Ontario");
	});

	it("keeps a state that the new country's list has", async () => {
		// Two countries that use the same code for different places, as ISO 3166-2 has them.
		const lists = { ...LISTS, Canada: [{ value: "NY", label: "Another NY" }] };
		const { make, model_events } = load({ docfields: ADDRESS, lists });
		const doc = { country: "United States" };
		const control = make({ df: df("state"), frm: form_of("Address", doc) });
		await settled();
		control.set_value("NY");

		doc.country = "Canada";
		model_events["Address/country"].forEach((handler) => handler("country", "Canada", doc));
		await settled();

		expect(control.value).toBe("NY");
	});

	it("ignores a country change of another document", async () => {
		const { make, model_events, server } = load({ docfields: ADDRESS });
		const control = make({ df: df("state"), frm: form_of("Address", { country: "United States" }) });
		await settled();
		server.mockClear();

		model_events["Address/country"].forEach((handler) => handler("country", "Canada", { country: "Canada" }));
		await settled();

		expect(server).not.toHaveBeenCalled();
		expect(control._data).toEqual(LISTS["United States"]);
	});

	it("follows the country box of a dialog, such as Quick Entry's, through its onchange", async () => {
		const { make } = load();
		const country = { df: { fieldname: "country" }, get_value: () => "Germany" };
		const layout = { fields: [{ fieldname: "state" }, { fieldname: "country" }], fields_dict: { country } };
		const control = make({ df: df("state"), layout });
		await settled();
		control.set_value("TX");

		country.df.onchange.call(country);
		await settled();

		expect(control._data).toEqual(LISTS.Germany);
		expect(control.value).toBe("");
	});

	it("pairs the state of ERPNext's Quick Entry address with its country_address field", async () => {
		const { make } = load();
		const country = { df: { fieldname: "country_address" }, get_value: () => "Canada" };
		const layout = { fields: [{ fieldname: "state" }, { fieldname: "country_address" }], fields_dict: { country_address: country } };

		const control = make({ df: df("state"), layout });
		await settled();

		expect(control._data).toEqual(LISTS.Canada);
	});

	it("keeps the dialog country field's own onchange", async () => {
		const { make } = load();
		const own = vi.fn();
		const country = { df: { fieldname: "country", onchange: own }, get_value: () => "Germany" };
		make({ df: df("state"), layout: { fields: [{ fieldname: "state" }, { fieldname: "country" }], fields_dict: { country } } });
		await settled();

		country.df.onchange.call(country, "event");

		expect(own).toHaveBeenCalledWith("event");
	});

	it("pairs billing_state with billing_country and shipping_state with shipping_country", async () => {
		const { make } = load({ docfields: ["Tax Rule/billing_country", "Tax Rule/shipping_country"] });
		const doc = { billing_country: "United States", shipping_country: "Canada" };
		const frm = form_of("Tax Rule", doc);

		const billing = make({ df: df("billing_state"), frm });
		const shipping = make({ df: df("shipping_state"), frm });
		await settled();

		expect(billing._data).toEqual(LISTS["United States"]);
		expect(shipping._data).toEqual(LISTS.Canada);
	});

	it("lists a table row's states by the row's own country, and follows a change of that row's country", async () => {
		const { make, model_events } = load({ docfields: ["Shipping Stop/state", "Shipping Stop/country"] });
		const row = { doctype: "Shipping Stop", country: "Canada" };
		const control = make({ df: df("state"), frm: form_of("Delivery Trip", { country: "United States" }), doc: row, grid_row: {} });
		await settled();
		expect(control._data).toEqual(LISTS.Canada);

		row.country = "Germany";
		model_events["Shipping Stop/country"].forEach((handler) => handler("country", "Germany", row));
		await settled();

		expect(control._data).toEqual(LISTS.Germany);
	});

	it("gives a Warehouse, which has no country field, the country of System Settings", async () => {
		const { make } = load({ sysdefaults: { country: "Germany" } });

		const control = make({ df: df("state"), frm: form_of("Warehouse", {}) });
		await settled();

		expect(control._data).toEqual(LISTS.Germany);
	});

	it("leaves the field to Frappe when this Frappe has no Autocomplete control", () => {
		const { make } = load({ docfields: ADDRESS, with_autocomplete: false });
		const opts = { df: df("state"), frm: form_of("Address", {}) };

		expect(make(opts)).toEqual({ stock: opts });
	});
});
