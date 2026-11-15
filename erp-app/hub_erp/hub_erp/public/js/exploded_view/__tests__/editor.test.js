// @vitest-environment jsdom
// The hotspot editor's keys and its side panel, driven through what the viewer calls (`attach`, `panel`, `keydown`) with a
// small fake of the viewer: a page of 100 × 100 points, drawn at one pixel a point.
import { describe, expect, it } from "vitest";
import { createEditor } from "../editor.js";

const SVG = "http://www.w3.org/2000/svg";

// The viewer draws a hotspot for each callout before the editor is attached.
function fakeViewer(spots) {
	const hotspot = (index) => ({ index, rect: document.createElementNS(SVG, "rect") });
	let hotspots = spots.map((_spot, index) => hotspot(index));
	let side = [];
	return {
		stage: document.createElement("div"),
		layer: document.createElementNS(SVG, "g"),
		toolbar: document.createElement("div"),
		translate: (text, ...values) => text.replace(/\{(\d+)\}/g, (_m, i) => values[i] ?? ""),
		focus() {},
		busy() {},
		preview() {},
		select() {},
		camera: () => ({ k: 1 }),
		page: () => ({ width: 100, height: 100 }),
		paperMove: (dx, dy) => [dx, dy],
		hotspots: () => hotspots,
		setHotspots(rows) {
			hotspots = rows.map((_row, index) => hotspot(index));
		},
		setSide(nodes) {
			side = nodes;
		},
		sideText: () => side.map((node) => node.textContent).join(" | "),
	};
}

const spot = (fields) => ({ key: "s1", callout_number: "7", x: 10, y: 10, w: 6, h: 4, anchors: null, checked: 0, source: "PDF text", ...fields });

// An editor on the viewer with `spots`, and the first callout selected when `select` is set.
function open(spots, { callouts = {}, select = true } = {}) {
	const editor = createEditor({ spots, callouts });
	const viewer = fakeViewer(spots);
	editor.attach(viewer);
	if (select) viewer.setSide(editor.panel(viewer.hotspots()[0]));
	const press = (key, mods = {}) => editor.keydown({ key, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...mods });
	return { editor, viewer, press, spots: () => editor.store.get() };
}

describe("the editor's keys", () => {
	it("move the selected callout one point with an arrow, ten with Shift, and mark it checked", () => {
		const { press, spots } = open([spot()]);

		expect(press("ArrowRight")).toBe(true);
		expect(press("ArrowDown", { shiftKey: true })).toBe(true);

		expect(spots()[0]).toMatchObject({ x: 11, y: 20, checked: 1 });
	});

	it("delete the selected callout with Delete; Ctrl+Z puts it back, and Ctrl+Shift+Z or Ctrl+Y deletes it again", () => {
		const { press, spots } = open([spot()]);

		expect(press("Delete")).toBe(true);
		expect(spots()).toEqual([]);
		expect(press("z", { ctrlKey: true })).toBe(true);
		expect(spots().map((one) => one.key)).toEqual(["s1"]);
		expect(press("Z", { ctrlKey: true, shiftKey: true })).toBe(true);
		expect(spots()).toEqual([]);
		press("z", { metaKey: true });
		expect(press("y", { ctrlKey: true })).toBe(true);
		expect(spots()).toEqual([]);
	});

	it("leave the other Ctrl keys, and Ctrl+Alt+Z, to the page", () => {
		const { press, spots } = open([spot()]);
		press("Delete");

		expect(press("s", { ctrlKey: true })).toBe(false);
		expect(press("z", { ctrlKey: true, altKey: true })).toBe(false);
		expect(spots()).toEqual([]);
	});

	it("start adding a callout with A and stop with Escape", () => {
		const { press, viewer } = open([spot()], { select: false });

		expect(press("a")).toBe(true);
		expect(viewer.stage.classList.contains("adding")).toBe(true);
		expect(press("Escape")).toBe(true);
		expect(viewer.stage.classList.contains("adding")).toBe(false);
		expect(press("A", { shiftKey: true })).toBe(false);
	});

	it("leave an arrow and Delete to the page when no callout is selected, and any other key when one is", () => {
		const { press: pressNone } = open([spot()], { select: false });
		const { press, spots } = open([spot()]);

		expect(pressNone("ArrowLeft")).toBe(false);
		expect(pressNone("Delete")).toBe(false);
		expect(press("x")).toBe(false);
		expect(spots()[0]).toMatchObject({ x: 10, y: 10, checked: 0 });
	});
});

describe("the side panel of a selected callout", () => {
	it("names the BOM line of its number", () => {
		const { viewer } = open([spot()], { callouts: { 7: [{ item_code: "BELT-1", item_name: "Belt" }] } });

		expect(viewer.sideText()).toContain("Belt | BOM: BELT-1");
	});

	it("says when no BOM line has its number", () => {
		const { viewer } = open([spot()], { callouts: { 5: [{ item_code: "BOLT-5", item_name: "Bolt" }] } });

		expect(viewer.sideText()).toContain("Not on the BOM | No line of the BOM has the number 7.");
	});

	it("says when the BOM has no callout numbers at all", () => {
		const { viewer } = open([spot()]);

		expect(viewer.sideText()).toContain("Not on the BOM | The BOM has no callout numbers to match. Check Exploded View Settings.");
	});

	it("asks for a number when it has none", () => {
		const { viewer } = open([spot({ callout_number: "" })]);

		expect(viewer.sideText()).toContain("No number yet | Type the callout number. A callout with no number cannot be saved.");
	});
});
