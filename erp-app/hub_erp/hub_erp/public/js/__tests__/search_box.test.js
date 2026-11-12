import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// A text box as `hub_erp.search.box` reads it: an element with a value and listeners.
function textBox() {
	const listeners = {};
	return {
		value: "",
		addEventListener: (event, handler) => (listeners[event] ||= []).push(handler),
		fire: (event, detail = {}) => (listeners[event] || []).forEach((handler) => handler(detail)),
	};
}

// A search the test answers by hand: `answer(n, rows)` settles the n-th question, `fail(n)` rejects it.
function search() {
	const asked = [];
	const ask = vi.fn((text) => new Promise((resolve, reject) => asked.push({ text, resolve, reject })));
	return {
		ask,
		asked,
		answer: async (n, rows) => {
			asked[n].resolve(rows);
			await vi.runAllTimersAsync();
		},
		fail: async (n) => {
			asked[n].reject(new Error("server error"));
			await vi.runAllTimersAsync();
		},
	};
}

function load(boot) {
	return runDeskScript("search/search_box.js", { frappe: { boot } }).hub_erp.search;
}

describe("the search box", () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => vi.useRealTimers());

	const typing = (input, text) => {
		input.value = text;
		input.fire("input");
	};

	it("asks once, 300 ms after the last key", () => {
		const input = textBox();
		const { ask } = search();
		load().box({ input, ask, show: vi.fn() });

		typing(input, "T8");
		vi.advanceTimersByTime(200);
		typing(input, "T85");
		vi.advanceTimersByTime(299);
		expect(ask).not.toHaveBeenCalled();

		vi.advanceTimersByTime(1);
		expect(ask.mock.calls).toEqual([["T85"]]);
	});

	it("asks at once on Enter, and not again when the pause ends", () => {
		const input = textBox();
		const { ask } = search();
		load().box({ input, ask, show: vi.fn() });

		typing(input, "T85");
		input.fire("keydown", { key: "Enter" });
		vi.advanceTimersByTime(1000);

		expect(ask.mock.calls).toEqual([["T85"]]);
	});

	it("asks nothing for text shorter than its fewest characters, and shows no answer", () => {
		const input = textBox();
		const { ask } = search();
		const show = vi.fn();
		load().box({ input, ask, show, min_chars: 2 });

		typing(input, " J ");
		vi.advanceTimersByTime(300);

		expect(ask).not.toHaveBeenCalled();
		expect(show.mock.calls).toEqual([[null, "J"]]);
	});

	it("shows only the answer to the newest text when an older answer comes back last", async () => {
		const input = textBox();
		const { ask, answer } = search();
		const show = vi.fn();
		load().box({ input, ask, show });

		typing(input, "T8");
		vi.advanceTimersByTime(300);
		typing(input, "T85");
		vi.advanceTimersByTime(300);
		await answer(1, ["T85-1"]);
		await answer(0, ["T80-1", "T85-1"]);

		expect(show.mock.calls).toEqual([[["T85-1"], "T85"]]);
	});

	it("shows nothing when the answer fails", async () => {
		const input = textBox();
		const { ask, fail } = search();
		const show = vi.fn();
		load().box({ input, ask, show });

		typing(input, "T85");
		vi.advanceTimersByTime(300);
		await fail(0);

		expect(show).not.toHaveBeenCalled();
	});

	it("drops what is waiting and the answer still to come when it is cancelled", async () => {
		const input = textBox();
		const { ask, answer } = search();
		const show = vi.fn();
		const box = load().box({ input, ask, show });

		typing(input, "T85");
		vi.advanceTimersByTime(300);
		typing(input, "T850");
		box.cancel();
		vi.advanceTimersByTime(1000);
		await answer(0, ["T85-1"]);

		expect(ask.mock.calls).toEqual([["T85"]]);
		expect(show).not.toHaveBeenCalled();
	});

	it("reads the text through `text()` when its own control waits for the pause", async () => {
		const { ask, answer } = search();
		const show = vi.fn();
		const box = load().box({ text: () => "jane", ask, show });

		box.run();
		await answer(0, ["CUST-0001"]);

		expect(show.mock.calls).toEqual([[["CUST-0001"], "jane"]]);
	});
});

describe("the fewest characters of a search", () => {
	it("are the DocType's search rule's, from the boot", () => {
		const search = load({ hub_erp_search: { min_chars: { Customer: 2 } } });

		expect(search.min_chars("Customer", 1)).toBe(2);
	});

	it("are the fallback for a DocType the boot holds no rule for", () => {
		const search = load({ hub_erp_search: { min_chars: { Customer: 2 } } });

		expect(search.min_chars("Serial No")).toBe(1);
		expect(load(undefined).min_chars("Customer", 3)).toBe(3);
	});
});
