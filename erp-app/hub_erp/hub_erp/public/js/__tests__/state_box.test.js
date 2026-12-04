import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// state_box.js against a fake of the framework version 16: a layout's (a form's or a dialog's) `replace_field` makes the new control with
// `make_control`, which picks the control class by the field type and passes `frm` (a form's box) and `layout`; the control
// calls `make`, then `make_input` when it renders; ControlAutocomplete keeps the list in `_data` (`set_data`) and shows a value as
// its label (`set_formatted_input`). The server answers as state_list/api.py does: `[{value, label}]`, the code and the name, from ISO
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

function load({ sysdefaults = { country: "United States" }, with_autocomplete = true, lists = LISTS } = {}) {
	class ControlData {
		constructor(opts) {
			Object.assign(this, opts);
		}
	}

	class ControlAutocomplete {
		constructor(opts) {
			Object.assign(this, opts);
			this.value = "";
			this.handlers = {};
			this.make();
			if (this.render_input) this.make_input();
		}

		make() {}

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

	const model_events = {};
	const alerts = [];
	const server = vi.fn(async (_method, args) => lists[args.country] || []);
	const form = { ControlData, make_control: (opts) => new form[`Control${opts.df.fieldtype.replace(/ /g, "")}`](opts) };
	if (with_autocomplete) form.ControlAutocomplete = ControlAutocomplete;
	const { hub_erp, sandbox } = runDeskScript(["state_box.js"], {
		frappe: {
			ui: { form },
			model: { on: (doctype, fieldname, fn) => (model_events[`${doctype}/${fieldname}`] ||= []).push(fn) },
			boot: { sysdefaults },
			show_alert: (alert) => alerts.push(alert.message),
		},
		globals: { __: (text, args = []) => text.replace(/\{(\d)\}/g, (_match, index) => args[index]) },
		server,
	});

	return { use: hub_erp.state_box.use, form, ControlAutocomplete, model_events, alerts, server, sandbox };
}

const df = (fieldname, extra = {}) => ({ fieldname, fieldtype: "Data", ...extra });

function form_of(doctype, doc) {
	return { doctype, doc };
}

// A form's or a dialog's layout as the framework version 16 has it: its boxes by name, made as Data, and `replace_field`, which makes the new box
// with `make_control` from the field it is given. A form's box knows its form (`frm`) and, in a table row's form, its row (`doc`).
function layout_of(form, names, { frm, doc, values = {} } = {}) {
	const layout = {
		fields_dict: {},
		replace_field(fieldname, field, render) {
			this.fields_dict[fieldname] = form.make_control({ df: { ...field, fieldname }, frm, doc, layout: this, render_input: render });
		},
	};
	for (const name of names) {
		layout.fields_dict[name] = new form.ControlData({ df: df(name), frm, doc, layout, get_value: () => values[name] || "" });
	}

	return layout;
}

describe("state_box", () => {
	beforeEach(() => vi.useFakeTimers({ toFake: ["setTimeout"] }));
	afterEach(() => vi.useRealTimers());

	async function settled() {
		await vi.advanceTimersByTimeAsync(0);
	}

	// The state box of a form of `doctype` with the document `doc`, turned by the helper.
	function formBox(doc, { doctype = "Address", country = "country", options = {} } = {}) {
		const loaded = load(options);
		const frm = form_of(doctype, doc);
		const layout = layout_of(loaded.form, ["state", "city", country], { frm });

		return { ...loaded, frm, layout, control: loaded.use(layout, "state", country) };
	}

	// The state box of a dialog (a Quick Entry) whose country box holds `values.country`.
	function dialogBox(values, options = {}) {
		const loaded = load(options);
		const layout = layout_of(loaded.form, ["state", "country"], { values });

		return { ...loaded, layout, country: layout.fields_dict.country, control: loaded.use(layout, "state", "country") };
	}

	it("turns the listed box of a form into the drop-down, and leaves the form's other boxes as the framework made them", () => {
		const { control, layout, ControlAutocomplete, form } = formBox({ country: "United States" });

		expect(control).toBeInstanceOf(ControlAutocomplete);
		expect(layout.fields_dict.state).toBe(control);
		expect(layout.fields_dict.city).toBeInstanceOf(form.ControlData);
	});

	it("keeps the drop-down a box already is, as when a table row's form is drawn again", () => {
		const { control, layout, use } = formBox({ country: "United States" });

		expect(use(layout, "state", "country")).toBe(control);
	});

	it("leaves the box to the framework when this framework version has no Autocomplete control", () => {
		const { control, form } = formBox({ country: "United States" }, { options: { with_autocomplete: false } });

		expect(control).toBeInstanceOf(form.ControlData);
	});

	it("lists the form's country's states and shows the stored code as the name", async () => {
		const { control, server } = formBox({ country: "United States" });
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
		const { control } = formBox({ country: "United States" });
		await settled();

		control.typed = typed;

		expect(control.get_input_value()).toBe(code);
		expect(control.validate(control.get_input_value())).toBe(code);
	});

	it("clears a state that is not on the country's list, and says so", async () => {
		const { control, alerts } = formBox({ country: "United States" });
		await settled();

		expect(control.validate("Bayern")).toBe("");
		expect(alerts).toEqual(["Bayern is not a state or province of United States."]);
	});

	it.each([
		["a country text that names no Country", "USA"],
		["a country with no subdivisions", "Monaco"],
	])("keeps a typed state for %s, and leaves the judgement to the server's check on save", async (_case, country) => {
		const doc = { country: "United States" };
		const { control, model_events, alerts } = formBox(doc);
		await settled();
		control.set_value("TX");

		doc.country = country;
		model_events["Address/country"].forEach((handler) => handler("country", country, doc));
		await settled();

		expect(control._data).toEqual([]);
		expect(control.value).toBe("TX");
		expect(control.validate("Texas")).toBe("Texas");
		expect(alerts).toEqual([]);
	});

	it("asks for the country first when there is none, and moves to the country box", async () => {
		const { control, layout, alerts } = formBox({ country: "" });
		layout.fields_dict.country.set_focus = vi.fn();
		await settled();

		control.handlers.focus.forEach((handler) => handler());

		expect(alerts).toEqual(["Choose the country first."]);
		expect(control.input.blur).toHaveBeenCalled();
		expect(layout.fields_dict.country.set_focus).toHaveBeenCalled();
		expect(control.validate("Texas")).toBe("");
	});

	it("reads the new country's list when the form's country changes, and clears a state the new list lacks", async () => {
		const doc = { country: "United States" };
		const { control, model_events } = formBox(doc);
		await settled();
		control.set_value("TX");

		doc.country = "Canada";
		model_events["Address/country"].forEach((handler) => handler("country", "Canada", doc));
		await settled();

		expect(control._data).toEqual(LISTS.Canada);
		expect(control.value).toBe("");
	});

	it("reads the other record's list when the form opens another record of the same DocType", async () => {
		const { control, frm } = formBox({ country: "United States", state: "TX" });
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
		const doc = { country: "United States" };
		const { control, model_events } = formBox(doc, { options: { lists } });
		await settled();
		control.set_value("NY");

		doc.country = "Canada";
		model_events["Address/country"].forEach((handler) => handler("country", "Canada", doc));
		await settled();

		expect(control.value).toBe("NY");
	});

	it("ignores a country change of another document", async () => {
		const { control, model_events, server } = formBox({ country: "United States" });
		await settled();
		server.mockClear();

		model_events["Address/country"].forEach((handler) => handler("country", "Canada", { country: "Canada" }));
		await settled();

		expect(server).not.toHaveBeenCalled();
		expect(control._data).toEqual(LISTS["United States"]);
	});

	it("follows the country box of a dialog through its onchange", async () => {
		const values = { country: "United States" };
		const { control, country } = dialogBox(values);
		await settled();
		control.set_value("TX");

		values.country = "Germany";
		country.df.onchange.call(country);
		await settled();

		expect(control._data).toEqual(LISTS.Germany);
		expect(control.value).toBe("");
	});

	it("keeps the dialog country field's own onchange", async () => {
		const own = vi.fn();
		const loaded = load();
		const layout = layout_of(loaded.form, ["state", "country"], { values: { country: "Germany" } });
		layout.fields_dict.country.df.onchange = own;
		loaded.use(layout, "state", "country");
		await settled();

		layout.fields_dict.country.df.onchange.call(layout.fields_dict.country, "event");

		expect(own).toHaveBeenCalledWith("event");
	});

	it("gives each box of a form its own country, as Tax Rule's billing and shipping states", async () => {
		const loaded = load();
		const frm = form_of("Tax Rule", { billing_country: "United States", shipping_country: "Canada" });
		const layout = layout_of(loaded.form, ["billing_state", "shipping_state"], { frm });

		const billing = loaded.use(layout, "billing_state", "billing_country");
		const shipping = loaded.use(layout, "shipping_state", "shipping_country");
		await settled();

		expect(billing._data).toEqual(LISTS["United States"]);
		expect(shipping._data).toEqual(LISTS.Canada);
	});

	it("lists a table row's states by the row's own country, and follows a change of that row's country", async () => {
		const loaded = load();
		const row = { doctype: "Shipping Stop", country: "Canada" };
		const layout = layout_of(loaded.form, ["state", "country"], { frm: form_of("Delivery Trip", { country: "United States" }), doc: row });
		const control = loaded.use(layout, "state", "country");
		await settled();
		expect(control._data).toEqual(LISTS.Canada);

		row.country = "Germany";
		loaded.model_events["Shipping Stop/country"].forEach((handler) => handler("country", "Germany", row));
		await settled();

		expect(control._data).toEqual(LISTS.Germany);
	});

	it("gives a box whose country is the site's, as a Warehouse's, the country of System Settings", async () => {
		const { control } = formBox({}, { doctype: "Warehouse", country: "System Settings", options: { sysdefaults: { country: "Germany" } } });
		await settled();

		expect(control._data).toEqual(LISTS.Germany);
	});
});
