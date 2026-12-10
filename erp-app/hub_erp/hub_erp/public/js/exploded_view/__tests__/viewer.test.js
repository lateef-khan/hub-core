// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../drawing.js", () => ({ openDrawing: () => new Promise(() => {}) }));

const { mountViewer } = await import("../viewer.js");

const VIEW = {
	name: "EV-0001",
	title: "GT85-YT101",
	bom: "BOM-GT85-YT101-001",
	callout_field: "callout_number",
	page_width: 1190,
	page_height: 842,
	hotspots: [
		{ callout_number: "37", x: 100, y: 100, w: 12, h: 10, lines: [{ name: "row-37", item_code: "YT101-037", item_name: "Motor hood", qty: 1, uom: "Nos" }] },
		{ callout_number: "38", x: 300, y: 200, w: 12, h: 10, lines: [{ name: "row-38", item_code: "YT101-038", item_name: "Left side rail", qty: 1, uom: "Nos" }] },
	],
};

let host;
let viewer;

beforeEach(() => {
	globalThis.ResizeObserver = class {
		observe() {}
		disconnect() {}
	};
	window.matchMedia = () => ({ matches: false });
	host = document.createElement("div");
	document.body.append(host);
});

afterEach(() => {
	viewer?.destroy();
	host.remove();
});

describe("mountViewer", () => {
	it("shows the picked callout's number and its part's name on the part card", () => {
		viewer = mountViewer(host, { view: VIEW });
		viewer.select("37");
		const card = host.querySelector("aside");
		expect(card.textContent).toContain("37");
		expect(card.textContent).toContain("Motor hood");
	});

	it("goes back to the whole drawing when the part card's × is pressed", () => {
		const onSelect = vi.fn();
		viewer = mountViewer(host, { view: VIEW, onSelect });
		viewer.select("37");
		host.querySelector("aside button[aria-label='Close']").click();
		expect(onSelect).toHaveBeenLastCalledWith(null);
		expect(viewer.selected()).toBe(null);
	});

	it("has the button to the part's page on the part card", () => {
		viewer = mountViewer(host, { view: VIEW });
		viewer.select("37");
		const open = host.querySelector("aside .ev-actions a");
		expect(open.textContent).toBe("Open the Item");
		expect(open.getAttribute("href")).toBe("/app/item/YT101-037");
	});

	it("leaves the button to the part's page out when openButton is false", () => {
		viewer = mountViewer(host, { view: VIEW, openButton: false });
		viewer.select("37");
		expect(host.querySelector("aside").textContent).toContain("Motor hood");
		expect(host.querySelector("aside .ev-actions")).toBeNull();
	});

	it("shows a note on the drawing", () => {
		viewer = mountViewer(host, { view: VIEW });
		viewer.note("YT101-020 has no callout on this drawing.");
		expect(host.querySelector(".ev-stage").textContent).toContain("YT101-020 has no callout on this drawing.");
	});
});
