// License: MIT
// When the grid asks the server for more rows, and how many.

// The page size a user gets until they set one (Menu > Rows per call). The site's "Max rows per call" still caps it.
export const DEFAULT_PAGE_SIZE = 100;

// How many rows before the last loaded row the next page is asked for, so it is there before the user arrives.
export const LOOKAHEAD_ROWS = 20;

// TanStack Query's `getNextPageParam`: the `start` the server named for the next page, undefined on the last.
export function nextPageParam(lastPage) {
	return lastPage && lastPage.next_start != null ? lastPage.next_start : undefined;
}

// Ask for the next page when the drawn rows reach the last LOOKAHEAD_ROWS of what is loaded. After a call for the
// next page fails, ask again only when the user scrolls, so a failing server is not asked again and again.
export function needsNextPage({ lastDrawn, rowCount, hasNextPage, busy, failed = false, scrolled = false }) {
	if (failed && !scrolled) return false;
	return !!hasNextPage && !busy && lastDrawn >= 0 && lastDrawn >= rowCount - LOOKAHEAD_ROWS;
}

// A page size from the user setting or the dialog: a whole number from 1 to the site's limit (when it is known).
// Anything else is the default, cut to the limit.
export function pageSizeFor(wanted, limit) {
	const size = Number.parseInt(wanted, 10);
	const chosen = Number.isFinite(size) && size >= 1 ? size : DEFAULT_PAGE_SIZE;
	return limit ? Math.min(chosen, limit) : chosen;
}

// Whether the "Loading..." line above the grid shows. A load of the next page does not show it: the line would push the
// grid down for a moment, and the page would get its own scroll bar.
export function showsBusyLine(fetching, fetchingNextPage) {
	return !!fetching && !fetchingNextPage;
}
