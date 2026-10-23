import { describe, expect, it } from "vitest";
import { actionOf, openState, stepIndex, withFiles } from "../viewer.js";

const file = (n) => ({ url: `/files/${n}.png`, name: `${n}.png`, image: true, src: "" });
const row = { item_code: "BOLT", attachment_count: 6, attachments: [file(0), file(1), file(2)] };
const all = [0, 1, 2, 3, 4, 5].map(file);

describe("openState", () => {
	it("opens on the file that was clicked, from the files the row has", () => {
		const state = openState(row, "/files/1.png");
		expect(state.files).toBe(row.attachments);
		expect(state.index).toBe(1);
		expect(state.wantsMore).toBe(false);
	});

	it("opens on the first file when the clicked file is not in the row", () => {
		expect(openState(row, "/files/nope.png").index).toBe(0);
	});

	it("waits for the whole list after a click on +N", () => {
		const state = openState(row);
		expect(state.wantsMore).toBe(true);
		expect(state.skip).toBe(3);
	});
});

describe("withFiles", () => {
	it("keeps the file the user is on when the whole list arrives", () => {
		const state = withFiles(openState(row, "/files/2.png"), all);
		expect(state.files).toBe(all);
		expect(state.index).toBe(2);
		expect(state.loading).toBe(false);
	});

	it("goes to the first file the row did not send after a click on +N", () => {
		expect(withFiles(openState(row), all).index).toBe(3);
	});

	it("stays on the last file when +N was clicked and the list is no longer than the row's", () => {
		expect(withFiles(openState(row), all.slice(0, 2)).index).toBe(1);
	});

	it("keeps the row's files when the list comes back empty", () => {
		const state = withFiles(openState(row, "/files/1.png"), []);
		expect(state.files).toBe(row.attachments);
		expect(state.loading).toBe(false);
	});
});

describe("stepIndex", () => {
	it("goes round at both ends", () => {
		expect(stepIndex(5, 6, 1)).toBe(0);
		expect(stepIndex(0, 6, -1)).toBe(5);
		expect(stepIndex(2, 6, 1)).toBe(3);
	});

	it("stays at 0 with no files", () => {
		expect(stepIndex(0, 0, 1)).toBe(0);
	});
});

describe("actionOf", () => {
	it("maps the arrow keys and Escape", () => {
		expect(actionOf("ArrowRight")).toBe("next");
		expect(actionOf("ArrowLeft")).toBe("prev");
		expect(actionOf("Escape")).toBe("close");
		expect(actionOf("a")).toBeNull();
	});
});
