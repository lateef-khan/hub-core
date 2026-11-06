// License: MIT
// How many rows the explorers' grids ask for in one call. When they ask for the next page is in ../virtual_list/paging.js.

// The page size a user gets until they set one (Menu > Rows per call). The site's "Max rows per call" still caps it.
export const DEFAULT_PAGE_SIZE = 100;

// A page size from the user setting or the dialog: a whole number from 1 to the site's limit (when it is known).
// Anything else is the default, cut to the limit.
export function pageSizeFor(wanted, limit) {
	const size = Number.parseInt(wanted, 10);
	const chosen = Number.isFinite(size) && size >= 1 ? size : DEFAULT_PAGE_SIZE;

	return limit ? Math.min(chosen, limit) : chosen;
}
