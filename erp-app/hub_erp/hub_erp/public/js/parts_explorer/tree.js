// License: MIT
// The rows the grid shows, in order: the top rows, and under each open row the rows it opened to.
// No Vue here, so the order can be tested without a browser.

export const LOADING = "loading";

// A row that can open: the server says it has rows under it. A page that already holds the matching rows under each
// top row (`expanded` in the answer of `get_page`) opens nothing: those rows are in the page.
export function canOpen(row, pageHoldsChildren) {
	return !!row.has_children && !pageHoldsChildren;
}

// What `get_children` needs to know about a row (see `rows.children` on the server).
export function nodeOf(row) {
	const { key, kind, item_code, indent, bom, stock_qty } = row;
	return { key, kind, item_code, indent, bom, stock_qty };
}

// `topRows`: the rows of the pages loaded, in order. `children`: the rows under a row's key once they arrive, or
// LOADING while they are on the way. `open`: the keys of the rows the user opened ({key: true}).
// Returns one entry for each row to draw: `{key, row, depth}`. A row that is opened and not yet answered is
// followed by one `{key, row: null, depth, loading: true}` entry for its "Loading..." line.
export function flatten(topRows, children, open) {
	const entries = [];
	const walk = (row) => {
		const depth = row.indent || 0;
		entries.push({ key: row.key, row, depth });
		if (!open[row.key]) return;
		const found = children[row.key];
		if (found === LOADING) {
			entries.push({ key: `loading:${row.key}`, row: null, depth: depth + 1, loading: true });
		} else if (Array.isArray(found)) {
			found.forEach(walk);
		}
	};
	topRows.forEach(walk);
	return entries;
}
