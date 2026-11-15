// License: MIT
// Where the tree picker's rows come from. `call(params, signal)` asks the server (tree_picker/api.py `rows`) and
// resolves to its answer; `args` are the field's: `{doctype, filters, reference_doctype}`.
//
// A small tree comes whole on the first ask (`complete`), and the page keeps it for a minute for every field with the
// same list and filters, so a form with three Warehouse fields reads it once. A big tree comes one level at a time, and
// its search runs on the server.

// How long a whole tree is kept. A row someone adds in that time shows on the next read; "Create a new ..." from the
// picker forgets the tree at once (`forget`).
const KEEP_MS = 60 * 1000;
// The wait after the last letter before a search is sent, so typing "warehouse" sends one search, not nine.
export const SEARCH_DELAY_MS = 150;

const kept = new Map();

const keyOf = (args) => JSON.stringify([args.doctype, args.filters ?? null, args.reference_doctype ?? null]);

export function createSource(call, args) {
	const key = keyOf(args);

	return {
		// The top of the tree: the whole tree when it is small.
		async start() {
			const hit = kept.get(key);
			if (hit && Date.now() - hit.at < KEEP_MS) return hit.answer;

			const answer = await call({ ...args });
			if (answer.complete) kept.set(key, { at: Date.now(), answer });
			return answer;
		},
		// One page of a group's rows: `{rows, more}`.
		children: (parent, start = 0) => call({ ...args, parent, start }),
		// The matches of `text` and the groups above them.
		search: (text, signal) => call({ ...args, txt: text }, signal).then((answer) => answer.rows),
		forget: () => kept.delete(key),
	};
}

// Runs `run(text, signal)` for the last text only: after `delay` ms with no new text, and with the search before it
// cancelled (its `signal` aborts), so an older answer that arrives late is never shown. `onResult(text, rows)` gets the
// answer, `onError(error)` a failure.
export function createSearcher({ run, onResult, onError = () => {}, delay = SEARCH_DELAY_MS }) {
	let timer = null;
	let controller = null;

	const stop = () => {
		clearTimeout(timer);
		timer = null;
		controller?.abort();
		controller = null;
	};

	return {
		search(text) {
			stop();
			timer = setTimeout(() => {
				const mine = new AbortController();
				controller = mine;
				run(text, mine.signal).then(
					(rows) => {
						if (!mine.signal.aborted) onResult(text, rows);
					},
					(error) => {
						if (!mine.signal.aborted) onError(error);
					},
				);
			}, delay);
		},
		stop,
	};
}
