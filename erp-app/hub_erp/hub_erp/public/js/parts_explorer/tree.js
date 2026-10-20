// License: MIT
// The rows the grid shows, in order: the top rows, and under each open row the rows it opened to.
// No Vue here, so the order can be tested without a browser.

export const LOADING = "loading";

// A row that can open: the server says it has rows under it. On a page that already holds the matching rows under
// each top row (`expanded` in the answer of `get_page`) the server says so only for a part with alternatives, and
// the row opens to those alone (`alternatives_only`).
export function canOpen(row) {
	return !!row.has_children;
}

// What `get_children` needs to know about a row (see `rows.children` on the server).
export function nodeOf(row) {
	const { key, kind, item_code, indent, bom, stock_qty } = row;
	return { key, kind, item_code, indent, bom, stock_qty };
}

// `topRows`: the rows of the pages loaded, in order. `children`: the rows under a row's key once they arrive, or
// LOADING while they are on the way. `open`: the keys of the rows the user opened ({key: true}).
// Returns one entry for each row to draw: `{key, row, depth, parent}`, `parent` being the row it opened under (null
// for a top row). A row that is opened and not yet answered is followed by one `{key, row: null, depth, loading: true}`
// entry for its "Loading..." line.
// A page that holds the matching rows below each top row has rows of a deeper `indent` among its top rows. The rows
// an open row opens to come after those, so they do not look like children of the row above them.
export function flatten(topRows, children, open) {
	const entries = [];
	const walk = (row, parent = null) => {
		entries.push({ key: row.key, row, depth: row.indent || 0, parent });
		if (!open[row.key]) return;
		underneath(row);
	};
	const underneath = (row) => {
		const found = children[row.key];
		if (found === LOADING) {
			entries.push({ key: `loading:${row.key}`, row: null, depth: (row.indent || 0) + 1, loading: true });
		} else if (Array.isArray(found)) {
			found.forEach((child) => walk(child, row));
		}
	};
	// The open top rows whose own rows wait for the rows of the page that sit below them.
	const waiting = [];
	for (const row of topRows) {
		while (waiting.length && (row.indent || 0) <= (waiting[waiting.length - 1].indent || 0)) underneath(waiting.pop());
		entries.push({ key: row.key, row, depth: row.indent || 0, parent: null });
		if (open[row.key]) waiting.push(row);
	}
	while (waiting.length) underneath(waiting.pop());
	return entries;
}
