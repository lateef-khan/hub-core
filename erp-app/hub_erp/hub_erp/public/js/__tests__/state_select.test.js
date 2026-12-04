// @vitest-environment jsdom
import jQuery from "jquery";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// state_select.js on a page of plain boxes: the country `<select>` and the state `<select>` of the shop's guest card. The server
// answers as state_list/api.py does, the code and the name from ISO 3166-2 (US-TX Texas, CA-ON Ontario, DE-BY Bayern).
const LISTS = {
	"United States": [
		{ value: "NY", label: "New York" },
		{ value: "TX", label: "Texas" },
	],
	Canada: [{ value: "ON", label: "Ontario" }],
	Germany: [{ value: "BY", label: "Bayern" }],
	Antarctica: [],
};
const $ = jQuery;

function setup(country) {
	document.body.innerHTML = `<select id="country"><option></option>${Object.keys(LISTS).map((name) => `<option>${name}</option>`)}</select><select id="state"></select>`;
	const $country = $("#country").val(country || "");
	const $state = $("#state");
	const server = vi.fn(async (_method, args) => LISTS[args.country]);
	const { hub_erp } = runDeskScript("state_select.js", { globals: { $, document }, server });

	return { $country, $state, server, picker: hub_erp.state_select.attach($state, $country) };
}

const shown = ($state) => $state.find("option").toArray().map((option) => [option.value, option.textContent]);
const settled = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("state_select", () => {
	beforeEach(() => {
		document.body.innerHTML = "";
	});

	it("lists the country's states by name, holding the code", async () => {
		const { $state, server } = setup("United States");
		await settled();

		expect(server).toHaveBeenCalledWith("hub_erp.state_list.api.states", { country: "United States" });
		expect(shown($state)).toEqual([
			["", "Choose a state or province"],
			["NY", "New York"],
			["TX", "Texas"],
		]);
	});

	it("asks for the country first while there is none, and the box is off", async () => {
		const { $state } = setup("");
		await settled();

		expect(shown($state)).toEqual([["", "Choose the country first"]]);
		expect($state.prop("disabled")).toBe(true);
	});

	it("reads the new country's list when the country changes, and drops the old pick", async () => {
		const { $state, $country, picker } = setup("United States");
		await settled();
		await picker.set("TX");
		expect($state.val()).toBe("TX");

		$country.val("Canada").trigger("change");
		await settled();

		expect(shown($state)).toEqual([
			["", "Choose a state or province"],
			["ON", "Ontario"],
		]);
		expect($state.val()).toBe("");
	});

	it("takes the state of a picked address after its country, once that country's list is here", async () => {
		const { $state, $country, picker } = setup("United States");
		await settled();

		$country.val("Germany").trigger("change");
		const done = picker.set("BY");
		await done;

		expect($state.val()).toBe("BY");
	});

	it("leaves the box empty for a code the country does not have", async () => {
		const { $state, picker } = setup("United States");
		await settled();

		await picker.set("BY");

		expect($state.val()).toBe("");
	});

	it("says so for a country with no states or provinces", async () => {
		const { $state } = setup("Antarctica");
		await settled();

		expect(shown($state)).toEqual([["", "No states or provinces"]]);
		expect($state.prop("disabled")).toBe(true);
	});
});

// state_select.js's `box` on a website page's framework dialog or web form (Webshop's New Address pop-up, the Address web form),
// against a fake of the framework's Data control: `make_input` makes the text box, `set_input` shows a value, `set_value` sets it, and the
// country field calls its `onchange` after its value is set.
class ControlData {
	constructor(opts) {
		Object.assign(this, opts);
		this.make_input();
	}

	make_input() {
		this.$input = $("<input>").appendTo(document.body);
	}

	set_input(value) {
		this.$input.val(value || "");
	}

	set_value(value) {
		this.set_input(value);
		return Promise.resolve();
	}

	get_value() {
		return this.$input.val();
	}
}

// A page with the helper loaded, and a dialog's state box and country box. `scripts` are the page's other scripts, after it.
function page(country_value, { scripts = [], frappe = {}, globals = {} } = {}) {
	document.body.innerHTML = "";
	const server = vi.fn(async (_method, args) => LISTS[args.country]);
	const country = { df: { fieldname: "country" }, value: country_value, get_value: () => country.value };
	const control = new ControlData({ df: { fieldname: "state", fieldtype: "Data" } });
	const loaded = runDeskScript(["state_select.js", ...scripts], { globals: { $, document, ...globals }, server, frappe });

	return { control, country, server, frappe: loaded.frappe, box: loaded.hub_erp.state_select.box };
}

async function settledAll() {
	for (let step = 0; step < 4; step += 1) await settled();
}

const $select = () => $("select");

describe("state_select's box on a website dialog", () => {
	beforeEach(() => {
		document.body.innerHTML = "";
	});

	it("shows the state box as the drop-down of the country's states, with the stored code picked", async () => {
		const { control, country, box } = page("United States");
		box(control, country);
		control.set_input("TX");
		await settledAll();

		expect(shown($select())).toEqual([
			["", "Choose a state or province"],
			["NY", "New York"],
			["TX", "Texas"],
		]);
		expect($select().val()).toBe("TX");
		expect(control.$input.css("display")).toBe("none");
	});

	it("keeps the code of the picked state in the field", async () => {
		const { control, country, box } = page("United States");
		box(control, country);
		await settledAll();

		$select().val("NY").trigger("change");

		expect(control.get_value()).toBe("NY");
	});

	it("reads the new country's list when the country changes, and clears a state the new list lacks", async () => {
		const { control, country, box } = page("United States");
		box(control, country);
		control.set_input("TX");
		await settledAll();

		country.value = "Canada";
		country.df.onchange.call(country);
		await settledAll();

		expect(shown($select())).toEqual([
			["", "Choose a state or province"],
			["ON", "Ontario"],
		]);
		expect(control.get_value()).toBe("");
	});

	it("takes the state of a picked address, set after its country", async () => {
		const { control, country, box } = page("United States");
		box(control, country);
		await settledAll();

		country.value = "Germany";
		country.df.onchange.call(country);
		control.set_value("BY");
		await settledAll();

		expect($select().val()).toBe("BY");
		expect(control.get_value()).toBe("BY");
	});

	it("puts one drop-down in place of a box, however often it is asked", async () => {
		const { control, country, box } = page("United States");

		box(control, country);
		box(control, country);
		await settledAll();

		expect($select()).toHaveLength(1);
	});
});

describe("the website places that call the box", () => {
	beforeEach(() => {
		document.body.innerHTML = "";
	});

	it("gives the Address web form's State box the drop-down once the framework has made the form", async () => {
		const ready = [];
		const { control, country, frappe } = page("Canada", {
			scripts: ["address_web_form.js"],
			frappe: { ready: (fn) => ready.push(fn) },
		});
		// The web form script of the framework version 16 makes the form in its own `frappe.ready`, which runs before this one.
		frappe.web_form = { fields_dict: { state: control, country } };

		ready.forEach((fn) => fn());
		await settledAll();

		expect(shown($select())).toEqual([
			["", "Choose a state or province"],
			["ON", "Ontario"],
		]);
	});

	it("gives the State box of Webshop's New Address pop-up on /cart the drop-down once the pop-up shows", async () => {
		const window = {};
		const { control, country } = page("Germany", { scripts: ["cart_address_state.js"], globals: { window } });
		$('<button class="btn-new-address">').appendTo(document.body).trigger("click");
		window.cur_dialog = { fields_dict: { state: control, country } };

		$(document).trigger("frappe.ui.Dialog:shown");
		await settledAll();

		expect(shown($select())).toEqual([
			["", "Choose a state or province"],
			["BY", "Bayern"],
		]);
	});
});
