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
