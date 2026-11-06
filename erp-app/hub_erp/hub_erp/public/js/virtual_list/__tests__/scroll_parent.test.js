// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { scrollParent } from "../scroll_parent.js";

function nest(...styles) {
	let parent = document.body;
	const made = styles.map((style) => {
		const element = document.createElement("div");
		element.style.cssText = style;
		parent.appendChild(element);
		parent = element;

		return element;
	});

	return made;
}

describe("scrollParent", () => {
	it("is the nearest ancestor that scrolls up and down", () => {
		const [outer, , , list] = nest("overflow-y: auto", "overflow-y: hidden", "overflow-y: scroll", "");

		expect(scrollParent(list)).toBe(list.parentElement);
		expect(scrollParent(list.parentElement.parentElement)).toBe(outer);
	});

	it("takes an ancestor that sets overflow for both directions", () => {
		const [shell, list] = nest("overflow: auto", "");

		expect(scrollParent(list)).toBe(shell);
	});

	it("is null when no ancestor scrolls", () => {
		const [, list] = nest("overflow: hidden", "");

		expect(scrollParent(list)).toBeNull();
	});
});
