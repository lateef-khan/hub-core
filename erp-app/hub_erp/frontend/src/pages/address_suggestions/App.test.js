import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { mountWith } from "../../shared/test-support.js";
import App from "./App.vue";

// The answers are the shape of Hub Core's `suggest` (geolocation/autocomplete/suggestions.py), with the board's rows.
const TACOMA = { id: "Geoapify|5194bd", main: "1313 Broadway", sub: "Tacoma, WA 98402, United States" };
const COLUMBUS = { id: "Geoapify|77aa01", main: "1313 Broad St", sub: "Columbus, OH 43205, United States" };
const GEOAPIFY = { text: "Powered by Geoapify", url: "https://www.geoapify.com/" };
const answer = (places, extra = {}) => ({ enabled: true, answered: true, places, credit: GEOAPIFY, osm: true, ...extra });
const PICKED = { address_line1: "1313 Broadway", city: "Tacoma", county: "Pierce County", state: "WA", pincode: "98402", country: "United States" };

let input;
let wrapper;

function fakeOptions(answers = {}) {
	return {
		suggest: vi.fn(async (text) => answers[text] ?? answer([])),
		pick: vi.fn(async (id) => (id === TACOMA.id ? PICKED : null)),
		fill: vi.fn(),
		stop: vi.fn(),
	};
}

async function show(options, first = null) {
	input = document.createElement("input");
	document.body.append(input);
	input.focus();
	wrapper = await mountWith(App, options, { input, first });
	return options;
}

async function type(text, { inputType = "insertText" } = {}) {
	input.value = text;
	input.dispatchEvent(new InputEvent("input", { inputType }));
	await vi.advanceTimersByTimeAsync(300);
	await flushPromises();
}

const rows = () => wrapper.findAll('[role="option"]').map((row) => row.text());
const key = (name) => input.dispatchEvent(new KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true }));

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
	wrapper?.unmount();
	input?.remove();
	vi.useRealTimers();
});

describe("the address suggestions", () => {
	it("asks once after a pause in the typing and lists each place, the street over the rest", async () => {
		const options = await show(fakeOptions({ "1313 Broad": answer([TACOMA, COLUMBUS]) }));

		input.value = "1313 Bro";
		input.dispatchEvent(new InputEvent("input", { inputType: "insertText" }));
		await vi.advanceTimersByTimeAsync(100);
		await type("1313 Broad");

		expect(options.suggest.mock.calls).toEqual([["1313 Broad"]]);
		expect(rows()).toEqual([
			"1313 BroadwayTacoma, WA 98402, United States",
			"1313 Broad StColumbus, OH 43205, United States",
		]);
		expect(input.getAttribute("aria-expanded")).toBe("true");
	});

	it("asks nothing for fewer than 3 letters", async () => {
		const options = await show(fakeOptions());

		await type("13");

		expect(options.suggest).not.toHaveBeenCalled();
	});

	it("opens no list for a value the browser's autofill puts in the box", async () => {
		const options = await show(fakeOptions({ "1313 Broadway": answer([TACOMA]) }));

		// Chrome fires a plain `input` event for its autofill: it has no `inputType`.
		await type("1313 Broadway", { inputType: "" });

		expect(options.suggest).not.toHaveBeenCalled();
		expect(wrapper.find('[role="listbox"]').exists()).toBe(false);
	});

	it("names the service that answered and OpenStreetMap at the foot of the list", async () => {
		await show(fakeOptions({ "1313 Broad": answer([TACOMA]) }));

		await type("1313 Broad");

		const links = wrapper.find("[data-credit]").findAll("a");
		expect(links.map((link) => [link.text(), link.attributes("href")])).toEqual([
			["Powered by Geoapify", "https://www.geoapify.com/"],
			["© OpenStreetMap contributors", "https://www.openstreetmap.org/copyright"],
		]);
	});

	it("names only OpenStreetMap when the service's credit is switched off", async () => {
		await show(fakeOptions({ "1313 Broad": answer([TACOMA], { credit: null }) }));

		await type("1313 Broad");

		expect(wrapper.find("[data-credit]").text()).toBe("© OpenStreetMap contributors");
	});

	it("says no address was found when the service has no match", async () => {
		await show(fakeOptions({ "88 Qqqzz Rd": answer([]) }));

		await type("88 Qqqzz Rd");

		expect(wrapper.find('[role="listbox"]').text()).toContain("No address found. Type the address yourself.");
	});

	it("stays a plain text box when no service answers", async () => {
		await show(fakeOptions({ "1313 Broad": { enabled: true, answered: false, places: [], credit: null, osm: false } }));

		await type("1313 Broad");

		expect(wrapper.find('[role="listbox"]').exists()).toBe(false);
	});

	it("stays a plain text box when the call fails", async () => {
		const options = fakeOptions();
		options.suggest = vi.fn(async () => {
			throw new Error("429");
		});
		await show(options);

		await type("1313 Broad");

		expect(wrapper.find('[role="listbox"]').exists()).toBe(false);
	});

	it("stops asking on the page once autocompletion is off", async () => {
		const options = await show(fakeOptions({ "1313 Broad": { enabled: false, answered: false, places: [], credit: null, osm: false } }));

		await type("1313 Broad");
		await type("1313 Broadway");

		expect(options.suggest).toHaveBeenCalledTimes(1);
		expect(options.stop).toHaveBeenCalled();
	});

	it("drops an answer to older text that comes after the answer to newer text", async () => {
		const options = fakeOptions();
		let late;
		options.suggest = vi.fn((text) =>
			text === "1313 Bro" ? new Promise((resolve) => (late = resolve)) : Promise.resolve(answer([COLUMBUS])),
		);
		await show(options);

		await type("1313 Bro");
		await type("1313 Broad");
		late(answer([TACOMA]));
		await flushPromises();

		expect(rows()).toEqual(["1313 Broad StColumbus, OH 43205, United States"]);
	});

	it("picks with the arrow keys and Enter, and fills the screen with the picked address", async () => {
		const options = await show(fakeOptions({ "1313 Broad": answer([TACOMA, COLUMBUS]) }));
		await type("1313 Broad");

		key("ArrowDown");
		await flushPromises();
		expect(input.getAttribute("aria-activedescendant")).toMatch(/-0$/);
		const enter = new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true });
		input.dispatchEvent(enter);
		await flushPromises();

		expect(enter.defaultPrevented).toBe(true);
		expect(options.pick).toHaveBeenCalledWith(TACOMA.id);
		expect(options.fill).toHaveBeenCalledWith(PICKED);
		expect(wrapper.find('[role="listbox"]').exists()).toBe(false);
	});

	it("picks a row with the mouse", async () => {
		const options = await show(fakeOptions({ "1313 Broad": answer([TACOMA, COLUMBUS]) }));
		await type("1313 Broad");

		await wrapper.findAll('[role="option"]')[0].trigger("mousedown");
		await flushPromises();

		expect(options.fill).toHaveBeenCalledWith(PICKED);
	});

	it("leaves Enter to the screen when no row is chosen", async () => {
		await show(fakeOptions({ "1313 Broad": answer([TACOMA]) }));
		await type("1313 Broad");

		const enter = new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true });
		input.dispatchEvent(enter);

		expect(enter.defaultPrevented).toBe(false);
	});

	it("closes on Escape and keeps what was typed, without closing the dialog around the box", async () => {
		await show(fakeOptions({ "1313 Broad": answer([TACOMA]) }));
		await type("1313 Broad");
		const dialog = vi.fn();
		document.body.addEventListener("keydown", dialog);

		key("Escape");
		await flushPromises();

		expect(wrapper.find('[role="listbox"]').exists()).toBe(false);
		expect(input.value).toBe("1313 Broad");
		expect(dialog).not.toHaveBeenCalled();
		document.body.removeEventListener("keydown", dialog);
	});

	it("shows the answer the loader already has for the text first typed", async () => {
		const options = fakeOptions();
		input = document.createElement("input");
		input.value = "1313 Broad";
		document.body.append(input);
		input.focus();
		wrapper = await mountWith(App, options, { input, first: { text: "1313 Broad", answer: answer([TACOMA]) } });

		expect(rows()).toEqual(["1313 BroadwayTacoma, WA 98402, United States"]);
		expect(options.suggest).not.toHaveBeenCalled();
	});
});
