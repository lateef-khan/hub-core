// License: MIT
// When a virtual list asks the server for more rows. The explorers' grids and the Field Service lists share these rules.

// How many rows before the last loaded row the next page is asked for, so it is there before the user arrives.
export const LOOKAHEAD_ROWS = 20;

// TanStack Query's `getNextPageParam`: the `start` the server named for the next page, undefined on the last.
export function nextPageParam(lastPage) {
	return lastPage && lastPage.next_start != null ? lastPage.next_start : undefined;
}

// Ask for the next page when the drawn rows reach the last `lookahead` rows of what is loaded (a list of tall rows asks for a
// smaller number). After a call for the next page fails, ask again only when the user scrolls, so a failing server is not asked
// again and again.
export function needsNextPage({ lastDrawn, rowCount, hasNextPage, busy, failed = false, scrolled = false, lookahead = LOOKAHEAD_ROWS }) {
	if (failed && !scrolled) return false;

	return !!hasNextPage && !busy && lastDrawn >= 0 && lastDrawn >= rowCount - lookahead;
}
