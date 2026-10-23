// License: MIT
// The boxes under the column headings. What the user types goes to the server (`filters.columns`, by column), which
// keeps the rows whose value has the text in it. No Vue here, so it can be tested without a browser.

// The delay between the last key and the call, so a word typed fast is one call.
export const FILTER_DELAY_MS = 350;

// The columns the server filters the plain list of Items by (`items.TEXT_COLUMNS`). The text under any other column is
// a BOM Item field: it needs a BOM.
const ITEM_COLUMNS = ["item_code", "item_name"];

// The texts with the blank ones left out and the rest trimmed: `{column: text}`.
export function cleanTexts(texts) {
	const clean = {};
	for (const [column, text] of Object.entries(texts || {})) {
		const trimmed = typeof text === "string" ? text.trim() : "";
		if (trimmed) clean[column] = trimmed;
	}
	return clean;
}

// The headings of the BOM Item fields with text under them. With no BOM chosen those texts match nothing.
export function lineOnlyLabels(texts, columns) {
	const labels = [];
	for (const column of columns) {
		if (column.filterable && !ITEM_COLUMNS.includes(column.id) && cleanTexts(texts)[column.id]) labels.push(column.header);
	}
	return labels;
}

// `fn` runs once, `ms` after the last call. `flush()` runs it now if a call is waiting; `cancel()` drops it.
export function debounce(fn, ms) {
	let timer = null;
	const run = () => {
		timer = null;
		fn();
	};
	const call = () => {
		clearTimeout(timer);
		timer = setTimeout(run, ms);
	};
	call.flush = () => {
		if (timer === null) return;
		clearTimeout(timer);
		run();
	};
	call.cancel = () => {
		clearTimeout(timer);
		timer = null;
	};
	return call;
}
