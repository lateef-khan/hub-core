// License: MIT
// The boxes under the column headings of an explorer's grid. What the user types goes to the server (`filters.columns`,
// by column), which keeps the rows whose value has the text in it. No Vue here, so it can be tested without a browser.

// The delay between the last key and the call, so a word typed fast is one call.
export const FILTER_DELAY_MS = 350;

// The texts with the blank ones left out and the rest trimmed: `{column: text}`.
export function cleanTexts(texts) {
	const clean = {};
	for (const [column, text] of Object.entries(texts || {})) {
		const trimmed = typeof text === "string" ? text.trim() : "";
		if (trimmed) clean[column] = trimmed;
	}
	return clean;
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

// The texts typed under the headings of a grid, kept in `typed` (a reactive object of the page). `typeIn` keeps a box's text
// and sends every text, cleaned, to `send` `ms` after the last key; `flush()` sends now (Enter); `drop(column)` forgets the
// text of a column the user hid and sends at once.
export function columnTexts(typed, send, ms = FILTER_DELAY_MS) {
	const later = debounce(() => send(cleanTexts(typed)), ms);

	return {
		typeIn(column, text) {
			typed[column] = text;
			later();
		},
		flush: later.flush,
		drop(column) {
			delete typed[column];
			later();
			later.flush();
		},
	};
}
