// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The loader (address_autocomplete.js) against a fake of the framework's Data control: the framework calls `make_input` to make a box, and a
// control knows its form (`frm`), its table row (`grid_row`) or its dialog (`layout`). The answers are the shape of Hub Core's
// `suggest` (geolocation/autocomplete/suggestions.py); the list itself is a stand-in, the framework UI kit part's tests are its own.
const ANSWER = { enabled: true, answered: true, places: [{ id: "Geoapify|1", main: "1313 Broadway", sub: "Tacoma" }], credit: null, osm: true, assets: "1700000000.5" };
const PICKED = { address_line1: "1313 Broadway", city: "Tacoma", county: "Pierce County", state: "WA", pincode: "98402", country: "United States" };

function load({ boot = { enable_address_autocompletion: 1 }, answer = ANSWER } = {}) {
	class ControlData {
		constructor(opts) {
			Object.assign(this, opts);
		}

		make_input() {
			this.input = document.createElement("input");
			this.wrapper = document.createElement("div");
			this.wrapper.append(this.input);
			document.body.append(this.wrapper);
		}
	}

	const server = vi.fn(async () => answer);
	const mount = vi.fn();
	const { frappe, sandbox, hub_erp } = runDeskScript(["address_autocomplete.js"], {
		frappe: { ui: { form: { ControlData } }, boot, meta: { get_docfield: vi.fn() }, model: { set_value: vi.fn() } },
		globals: { document, URLSearchParams, getComputedStyle, hub_erp: { address_suggestions: { mount } } },
		server,
	});

	function box(df, opts = {}) {
		const control = new frappe.ui.form.ControlData({ df: { fieldtype: "Data", ...df }, ...opts });
		control.make_input();
		return control;
	}

	return { frappe, sandbox, server, data: hub_erp.data, mount, box };
}

// The browser loads the list's script and style; jsdom loads nothing, so the test says they are loaded.
function loadThePart() {
	document.head.querySelectorAll("script, link").forEach((element) => element.onload?.());
}

async function type(input, text, inputType = "insertText") {
	input.value = text;
	input.dispatchEvent(new InputEvent("input", { inputType }));
	// The answer comes back before the person types again.
	await new Promise((resolve) => setTimeout(resolve, 0));
}

function form(fieldnames) {
	const values = {};
	return { values, fields_dict: Object.fromEntries(fieldnames.map((name) => [name, {}])), set_value: vi.fn((name, value) => (values[name] = value)) };
}

afterEach(() => {
	document.body.innerHTML = "";
	document.head.innerHTML = "";
});

describe("address_autocomplete", () => {
	it("asks Hub Core for the first text typed in a form's Address Line 1, then loads the list of this build and mounts it with that answer", async () => {
		const { box, server, data, mount } = load();
		const control = box({ fieldname: "address_line1" }, { frm: form(["address_line1"]) });

		await type(control.input, "1313 Broad");
		await vi.waitFor(() => expect(document.head.querySelector("script")).not.toBeNull());
		loadThePart();
		await vi.waitFor(() => expect(mount).toHaveBeenCalled());

		expect(server).toHaveBeenCalledWith("hub_erp.geolocation.autocomplete.api.suggest", { text: "1313 Broad" });
		// A GET with no Desk dialog on a failure.
		expect(data.read.mock.calls[0][3]).toEqual({ type: "GET", silent: true });
		expect(document.head.querySelector("script").getAttribute("src")).toBe("/assets/hub_erp/frontend/address_suggestions/address_suggestions.js?v=1700000000.5");
		const [host, props] = mount.mock.calls[0];
		expect(props).toEqual({ input: control.input, first: { text: "1313 Broad", answer: ANSWER } });
		expect(host.previousElementSibling).toBe(control.input);
	});

	it("leaves the box plain when the list fails to load, asks no more as the person types on, and loads it again for the next box", async () => {
		const { box, server, mount } = load();
		const control = box({ fieldname: "address_line1" }, { frm: form(["address_line1"]) });

		await type(control.input, "1313 Broad");
		await vi.waitFor(() => expect(document.head.querySelector("script")).not.toBeNull());
		document.head.querySelector("script").onerror(new Event("error"));
		await type(control.input, "1313 Broadw");
		await type(control.input, "1313 Broadwa");

		expect(server).toHaveBeenCalledTimes(1);
		expect(mount).not.toHaveBeenCalled();

		document.head.innerHTML = "";
		const next = box({ fieldname: "address_line1" }, { frm: form(["address_line1"]) });
		await type(next.input, "1313 Broad");
		await vi.waitFor(() => expect(document.head.querySelector("script")).not.toBeNull());
		loadThePart();

		await vi.waitFor(() => expect(mount).toHaveBeenCalledTimes(1));
	});

	it.each([
		["address_line_1, the other spelling", { fieldname: "address_line_1" }, true],
		["Address Line 2", { fieldname: "address_line2" }, false],
		["a Link field named address_line1", { fieldname: "address_line1", fieldtype: "Link" }, false],
	])("gives the list to %s: %s", async (_name, df, gets) => {
		const { box, server } = load();
		const control = box(df, { frm: form([df.fieldname]) });

		await type(control.input, "1313 Broad");

		expect(server.mock.calls.length).toBe(gets ? 1 : 0);
	});

	it("gives the list to a dialog's box, as the framework's quick entry and Webshop's New Address pop-up are dialogs", async () => {
		const { box, server } = load();
		const layout = { fields_dict: { address_line1: {} }, set_value: vi.fn() };
		const control = box({ fieldname: "address_line1" }, { layout });

		await type(control.input, "1313 Broad");

		expect(server).toHaveBeenCalledTimes(1);
	});

	it("leaves a box outside a form or dialog alone, such as a list's filter", async () => {
		const { box, server } = load();
		const control = box({ fieldname: "address_line1" });

		await type(control.input, "1313 Broad");

		expect(server).not.toHaveBeenCalled();
	});

	it("asks nothing on the Desk when Enable Address Autocompletion is off", async () => {
		const { box, server } = load({ boot: { enable_address_autocompletion: 0 } });
		const control = box({ fieldname: "address_line1" }, { frm: form(["address_line1"]) });

		await type(control.input, "1313 Broad");

		expect(server).not.toHaveBeenCalled();
	});

	it("asks nothing for the browser's autofill, which sets the box with no inputType", async () => {
		const { box, server } = load();
		const control = box({ fieldname: "address_line1" }, { frm: form(["address_line1"]) });

		await type(control.input, "1313 Broadway", "");

		expect(server).not.toHaveBeenCalled();
	});

	it("stops asking on a shop page once the first answer says autocompletion is off", async () => {
		const { box, server, mount } = load({ boot: {}, answer: { enabled: false } });
		const first = box({ fieldname: "address_line1" }, { layout: { fields_dict: {} } });
		const second = box({ fieldname: "address_line1" }, { layout: { fields_dict: {} } });

		await type(first.input, "1313 Broad");
		await type(second.input, "1313 Broad");

		expect(server).toHaveBeenCalledTimes(1);
		expect(mount).not.toHaveBeenCalled();
	});

	it("fills a picked address into the form's fields by the one name list, under the names this form has", () => {
		const { sandbox } = load();
		const frm = form(["address_line_1", "city", "state", "zip_code", "country"]);
		const screen = { has: (name) => name in frm.fields_dict, set: frm.set_value };

		sandbox.hub_erp.address_autocomplete.fill(screen, PICKED);

		expect(frm.values).toEqual({ address_line_1: "1313 Broadway", city: "Tacoma", state: "WA", zip_code: "98402", country: "United States" });
	});

	it("sets the country before the state, as the State box lists the states of the country it has", () => {
		const { sandbox } = load();
		const frm = form(["state", "country"]);
		const screen = { has: (name) => name in frm.fields_dict, set: frm.set_value };

		sandbox.hub_erp.address_autocomplete.fill(screen, PICKED);

		expect(frm.set_value.mock.calls.map(([name]) => name)).toEqual(["country", "state"]);
	});

	it("fills a dialog through the dialog's own set_value", async () => {
		const { box, mount } = load();
		const layout = { fields_dict: { address_line1: {}, city: {}, pincode: {} }, set_value: vi.fn() };
		const control = box({ fieldname: "address_line1" }, { layout });
		await type(control.input, "1313 Broad");
		await vi.waitFor(() => expect(document.head.querySelector("script")).not.toBeNull());
		loadThePart();
		await vi.waitFor(() => expect(mount).toHaveBeenCalled());

		mount.mock.calls[0][2].fill(PICKED);

		expect(layout.set_value.mock.calls).toEqual([
			["address_line1", "1313 Broadway"],
			["city", "Tacoma"],
			["pincode", "98402"],
		]);
	});
});
