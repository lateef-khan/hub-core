import { describe, expect, it, vi } from "vitest";
import { createStore, EDITOR_SOURCE, HISTORY } from "../store.js";

const spot = (key, callout, extra = {}) => ({ key, callout_number: callout, x: 1, y: 2, w: 6, h: 4, anchors: null, checked: 0, source: "PDF text", ...extra });
const numbers = (store) => store.get().map((one) => one.callout_number);

describe("add", () => {
	it("appends a checked spot from the editor with a new key", () => {
		const store = createStore([spot("a", "1")]);
		const made = store.add({ x: 5, y: 6, w: 8, h: 6 });
		expect(made).toMatchObject({ x: 5, y: 6, w: 8, h: 6, callout_number: "", checked: 1, source: EDITOR_SOURCE, anchors: null });
		expect(store.get().map((one) => one.key)).toEqual(["a", made.key]);
	});

	it("gives every new spot its own key, even after an undo", () => {
		const store = createStore([]);
		const first = store.add({ x: 1, y: 1, w: 2, h: 2 });
		store.undo();
		const second = store.add({ x: 1, y: 1, w: 2, h: 2 });
		expect(second.key).not.toBe(first.key);
	});

	it("cleans a number it is given", () => {
		const made = createStore([]).add({ x: 1, y: 1, w: 2, h: 2, callout_number: " 11~3 " });
		expect(made.callout_number).toBe("11-3");
	});
});

describe("update", () => {
	it("changes only the named spot and the named values", () => {
		const store = createStore([spot("a", "1"), spot("b", "2")]);
		store.update("b", { x: 50, checked: 1 });
		expect(store.find("b")).toMatchObject({ x: 50, y: 2, checked: 1, callout_number: "2" });
		expect(store.find("a")).toEqual(spot("a", "1"));
	});

	it("cleans a changed number", () => {
		const store = createStore([spot("a", "1")]);
		store.update("a", { callout_number: " 95 " });
		expect(numbers(store)).toEqual(["95"]);
	});

	it("adds nothing to the history when no value changes", () => {
		const store = createStore([spot("a", "1")]);
		store.update("a", { x: 1 });
		expect(store.canUndo()).toBe(false);
	});
});

describe("remove", () => {
	it("drops the spot and keeps the others in order", () => {
		const store = createStore([spot("a", "1"), spot("b", "2"), spot("c", "3")]);
		store.remove("b");
		expect(numbers(store)).toEqual(["1", "3"]);
	});
});

describe("undo and redo", () => {
	it("steps back through add, change and remove, and forward again", () => {
		const store = createStore([spot("a", "1")]);
		const made = store.add({ x: 1, y: 1, w: 2, h: 2, callout_number: "2" });
		store.update(made.key, { callout_number: "3" });
		store.remove("a");
		expect(numbers(store)).toEqual(["3"]);
		store.undo();
		expect(numbers(store)).toEqual(["1", "3"]);
		store.undo();
		expect(numbers(store)).toEqual(["1", "2"]);
		store.undo();
		expect(numbers(store)).toEqual(["1"]);
		expect(store.canUndo()).toBe(false);
		store.redo();
		store.redo();
		store.redo();
		expect(numbers(store)).toEqual(["3"]);
		expect(store.canRedo()).toBe(false);
	});

	it("brings a removed spot back where it was, with its key", () => {
		const store = createStore([spot("a", "1"), spot("b", "2"), spot("c", "3")]);
		store.remove("b");
		store.undo();
		expect(store.get().map((one) => one.key)).toEqual(["a", "b", "c"]);
	});

	it("forgets the redo steps when there is a new change", () => {
		const store = createStore([spot("a", "1")]);
		store.update("a", { x: 9 });
		store.undo();
		store.update("a", { x: 7 });
		expect(store.canRedo()).toBe(false);
		expect(store.redo()).toBe(false);
	});

	it("keeps at most 200 steps", () => {
		const store = createStore([spot("a", "1")]);
		for (let i = 0; i < HISTORY + 10; i++) store.update("a", { x: 100 + i });
		let steps = 0;
		while (store.undo()) steps++;
		expect(steps).toBe(HISTORY);
	});
});

describe("reset and subscribe", () => {
	it("reset takes new spots and forgets the history", () => {
		const store = createStore([spot("a", "1")]);
		store.update("a", { x: 9 });
		store.reset([spot("z", "26")]);
		expect(numbers(store)).toEqual(["26"]);
		expect(store.canUndo()).toBe(false);
	});

	it("tells a listener after each change, undo and reset, until it unsubscribes", () => {
		const store = createStore([spot("a", "1")]);
		const listener = vi.fn();
		const stop = store.subscribe(listener);
		store.update("a", { x: 9 });
		store.undo();
		store.reset([]);
		expect(listener).toHaveBeenCalledTimes(3);
		stop();
		store.add({ x: 1, y: 1, w: 2, h: 2 });
		expect(listener).toHaveBeenCalledTimes(3);
	});
});
