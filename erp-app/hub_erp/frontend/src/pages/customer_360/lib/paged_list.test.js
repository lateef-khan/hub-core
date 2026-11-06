import { describe, expect, it, vi } from "vitest";
import { usePagedList } from "./paged_list.js";

const page = (names, next_start, total = 10) => ({ rows: names.map((name) => ({ name })), total, next_start });
const key = (row) => row.name;

describe("usePagedList", () => {
	it("starts with the first page and asks for the next from the start the server named", async () => {
		const load = vi.fn(async () => page(["c", "d"], null));
		const list = usePagedList(load, key);
		list.first(page(["a", "b"], 2));
		expect(list.hasMore.value).toBe(true);

		await list.more();

		expect(load).toHaveBeenCalledWith(2);
		expect(list.rows.value.map(key)).toEqual(["a", "b", "c", "d"]);
		expect(list.hasMore.value).toBe(false);
	});

	it("asks for nothing after the last page", async () => {
		const load = vi.fn();
		const list = usePagedList(load, key);
		list.first(page(["a"], null, 1));

		await list.more();

		expect(load).not.toHaveBeenCalled();
	});

	it("does not draw a row twice when an event moved it to the next page", async () => {
		const list = usePagedList(async () => page(["b", "c"], null), key);
		list.first(page(["a", "b"], 2));

		await list.more();

		expect(list.rows.value.map(key)).toEqual(["a", "b", "c"]);
	});

	it("keeps two rows of one page that are alike", () => {
		const list = usePagedList(vi.fn(), key);
		list.first(page(["a", "a"], null, 2));

		expect(list.rows.value).toHaveLength(2);
	});

	it("asks one page at a time", async () => {
		let release;
		const load = vi.fn(() => new Promise((resolve) => (release = resolve)));
		const list = usePagedList(load, key);
		list.first(page(["a"], 1));

		const first = list.more();
		await list.more();
		release(page(["b"], null));
		await first;

		expect(load).toHaveBeenCalledTimes(1);
	});

	it("stops with a failure that the next call to more tries again", async () => {
		const load = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(page(["b"], null));
		const list = usePagedList(load, key);
		list.first(page(["a"], 1));

		await list.more();
		expect(list.failed.value).toBe(true);
		expect(list.rows.value.map(key)).toEqual(["a"]);

		await list.more();
		expect(list.failed.value).toBe(false);
		expect(list.rows.value.map(key)).toEqual(["a", "b"]);
	});

	it("drops a page that arrives after the list started again", async () => {
		let release;
		const list = usePagedList(() => new Promise((resolve) => (release = resolve)), key);
		list.first(page(["a"], 1));
		const late = list.more();

		list.first(page(["x"], null, 1));
		release(page(["b"], null));
		await late;

		expect(list.rows.value.map(key)).toEqual(["x"]);
	});
});
