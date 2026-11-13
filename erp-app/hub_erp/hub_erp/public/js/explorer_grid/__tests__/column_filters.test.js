import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FILTER_DELAY_MS, cleanTexts, columnTexts, debounce } from "../column_filters.js";

describe("cleanTexts", () => {
	it("trims the texts and leaves out the blank ones", () => {
		expect(cleanTexts({ item_code: " BO ", item_name: "", dyaco_no: "   " })).toEqual({ item_code: "BO" });
		expect(cleanTexts(undefined)).toEqual({});
	});
});

describe("debounce", () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => vi.useRealTimers());

	it("runs once, a moment after the last call", () => {
		const fn = vi.fn();
		const call = debounce(fn, FILTER_DELAY_MS);
		call();
		vi.advanceTimersByTime(FILTER_DELAY_MS - 1);
		call();
		vi.advanceTimersByTime(FILTER_DELAY_MS - 1);
		expect(fn).not.toHaveBeenCalled();
		vi.advanceTimersByTime(1);
		expect(fn).toHaveBeenCalledTimes(1);
	});

	it("runs a waiting call at once on flush, and only once", () => {
		const fn = vi.fn();
		const call = debounce(fn, FILTER_DELAY_MS);
		call.flush();
		expect(fn).not.toHaveBeenCalled();
		call();
		call.flush();
		vi.advanceTimersByTime(FILTER_DELAY_MS * 2);
		expect(fn).toHaveBeenCalledTimes(1);
	});

	it("drops a waiting call on cancel", () => {
		const fn = vi.fn();
		const call = debounce(fn, FILTER_DELAY_MS);
		call();
		call.cancel();
		vi.advanceTimersByTime(FILTER_DELAY_MS * 2);
		expect(fn).not.toHaveBeenCalled();
	});
});

describe("columnTexts", () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => vi.useRealTimers());

	it("sends every box's text, cleaned, a moment after the last key", () => {
		const send = vi.fn();
		const texts = columnTexts({}, send);

		texts.typeIn("item_code", "BO");
		texts.typeIn("item_name", " Belt ");
		texts.typeIn("dyaco_no", " ");
		vi.advanceTimersByTime(FILTER_DELAY_MS);

		expect(send.mock.calls).toEqual([[{ item_code: "BO", item_name: "Belt" }]]);
	});

	it("sends at once on Enter", () => {
		const send = vi.fn();
		const texts = columnTexts({}, send);

		texts.typeIn("item_code", "BO");
		texts.flush();

		expect(send.mock.calls).toEqual([[{ item_code: "BO" }]]);
	});

	it("forgets the text of a column the user hid, and sends the rest at once", () => {
		const send = vi.fn();
		const typed = {};
		const texts = columnTexts(typed, send);
		texts.typeIn("item_code", "BO");
		texts.typeIn("item_name", "Belt");
		texts.flush();

		texts.drop("item_name");

		expect(send.mock.calls.at(-1)).toEqual([{ item_code: "BO" }]);
		expect(typed).toEqual({ item_code: "BO" });
	});
});
