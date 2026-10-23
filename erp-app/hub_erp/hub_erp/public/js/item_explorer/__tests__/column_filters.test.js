import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FILTER_DELAY_MS, cleanTexts, debounce, lineOnlyLabels } from "../column_filters.js";

describe("cleanTexts", () => {
	it("trims the texts and leaves out the blank ones", () => {
		expect(cleanTexts({ item_code: " BO ", item_name: "", dyaco_no: "   " })).toEqual({ item_code: "BO" });
		expect(cleanTexts(undefined)).toEqual({});
	});
});

describe("lineOnlyLabels", () => {
	const columns = [
		{ id: "item_code", header: "Item", filterable: true },
		{ id: "item_name", header: "Item Name", filterable: true },
		{ id: "dyaco_no", header: "Dyaco No.", filterable: true },
		{ id: "stock", header: "Stock", filterable: false },
	];

	it("names the headings of the BOM Item fields that have text under them", () => {
		expect(lineOnlyLabels({ item_code: "BO", dyaco_no: "7" }, columns)).toEqual(["Dyaco No."]);
	});

	it("names none when the text is under Item or Item Name only, which list Items with no BOM", () => {
		expect(lineOnlyLabels({ item_code: "BO", item_name: "bolt" }, columns)).toEqual([]);
		expect(lineOnlyLabels({ dyaco_no: "  " }, columns)).toEqual([]);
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
