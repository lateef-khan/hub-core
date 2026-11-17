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
