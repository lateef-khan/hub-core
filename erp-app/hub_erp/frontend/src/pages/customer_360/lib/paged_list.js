// License: MIT
// A list the summary reads a page at a time (`customer_360.machines_page`, `history_page`): a page is `{rows, next_start}` (and
// `total` for the units), and `next_start` is what the next page is asked with as `start`, null on the last. The card draws `rows` in the shared virtual list, which
// calls `more` when the user scrolls near the end of what is loaded.
import { computed, ref } from "vue";

// `load(start)` reads the page from `start` on. `contentKey(row)` says when two rows are the same record: an event that happens
// between two pages moves the rows after it, and the row that moved to the next page is dropped there, not drawn twice.
export function usePagedList(load, contentKey) {
	const rows = ref([]);
	const total = ref(0);
	const nextStart = ref(null);
	const busy = ref(false);
	const failed = ref(false);
	// A new `first` drops the answer of a call still on its way.
	let generation = 0;

	function take(page) {
		const seen = new Set(rows.value.map(contentKey));
		rows.value = [...rows.value, ...page.rows.filter((row) => !seen.has(contentKey(row)))];
		total.value = page.total;
		nextStart.value = page.next_start ?? null;
	}

	// The first page: the list starts again from it.
	function first(page) {
		generation += 1;
		rows.value = [];
		failed.value = false;
		take(page);
	}

	// The next page, if there is one and none is on its way. A failure waits for the user: the list asks again only after they
	// scroll (see VirtualList's `failed`) or press Try again.
	async function more() {
		if (busy.value || nextStart.value === null) return;
		const mine = generation;
		busy.value = true;
		failed.value = false;
		try {
			const page = await load(nextStart.value);
			if (mine === generation) take(page);
		} catch {
			if (mine === generation) failed.value = true;
		} finally {
			busy.value = false;
		}
	}

	return { rows, total, hasMore: computed(() => nextStart.value !== null), busy, failed, first, more };
}
