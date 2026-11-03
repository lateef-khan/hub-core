import { describe, expect, it } from "vitest";
import { BUSY_CLASS, showBusy } from "../busy_button.js";

function fakeButton() {
	const classes = new Set();
	const attributes = {};

	return {
		classList: { toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)), contains: (name) => classes.has(name) },
		setAttribute: (name, value) => (attributes[name] = value),
		attributes,
	};
}

describe("showBusy", () => {
	it("spins the button while the grid is busy and stops when it is idle", () => {
		const button = fakeButton();

		showBusy(button, true);
		expect(button.classList.contains(BUSY_CLASS)).toBe(true);
		expect(button.attributes["aria-busy"]).toBe("true");

		showBusy(button, false);
		expect(button.classList.contains(BUSY_CLASS)).toBe(false);
		expect(button.attributes["aria-busy"]).toBe("false");
	});

	it("does nothing without a button (a grid in a dialog)", () => {
		expect(() => showBusy(null, true)).not.toThrow();
	});
});
