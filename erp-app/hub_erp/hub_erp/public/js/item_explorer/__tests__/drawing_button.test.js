// License: MIT
import { describe, expect, it } from "vitest";
import { drawingControl, showDrawingHint, viewToOpen } from "../drawing_button.js";

const one = [{ view: "GT85", title: "GT85 front" }];
const two = [...one, { view: "GT85-B", title: "" }];

describe("drawingControl", () => {
	it("shows nothing for a BOM with no drawing", () => {
		expect(drawingControl([], "")).toBeNull();
	});

	it("is one plain button for one drawing, lit while its pane is open", () => {
		expect(drawingControl(one, "")).toEqual({ kind: "button", active: false });
		expect(drawingControl(one, "GT85")).toEqual({ kind: "button", active: true });
	});

	it("is a group for several drawings, with Hide only while the pane is open", () => {
		expect(drawingControl(two, "")).toEqual({
			kind: "group",
			items: [
				{ view: "GT85", title: "GT85 front", active: false },
				{ view: "GT85-B", title: "GT85-B", active: false },
			],
			hide: false,
		});
		const open = drawingControl(two, "GT85-B");
		expect(open.hide).toBe(true);
		expect(open.items.map((item) => item.active)).toEqual([false, true]);
	});
});

describe("showDrawingHint", () => {
	it("tells a user who never opened a drawing, until the pane is open", () => {
		expect(showDrawingHint({ hasDrawing: true, open: "", seen: false })).toBe(true);
		expect(showDrawingHint({ hasDrawing: true, open: "GT85", seen: false })).toBe(false);
		expect(showDrawingHint({ hasDrawing: true, open: "", seen: true })).toBe(false);
		expect(showDrawingHint({ hasDrawing: false, open: "", seen: false })).toBe(false);
	});
});

describe("viewToOpen", () => {
	it("opens the view a link asked for, else the first, else none", () => {
		expect(viewToOpen(two, "GT85-B")).toBe("GT85-B");
		expect(viewToOpen(two, "GONE")).toBe("GT85");
		expect(viewToOpen(two)).toBe("GT85");
		expect(viewToOpen([], "GT85")).toBe("");
	});
});
