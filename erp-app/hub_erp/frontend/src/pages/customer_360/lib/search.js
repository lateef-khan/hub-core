// License: MIT
// The search box: asks the server after a pause in typing, and drops the answer of a search the user has typed past.

export const MIN_LENGTH = 2;
export const PAUSE_MS = 250;

// `find(text)` returns a promise of rows. `ask(text, done)` calls `done(rows)` for the last text asked, after the pause, and
// `done([])` at once for a text that is too short. `cancel()` drops whatever is waiting or on its way.
export function createSearch(find, { pause = PAUSE_MS, minLength = MIN_LENGTH } = {}) {
	let timer = null;
	let latest = 0;
	const cancel = () => {
		latest++;
		clearTimeout(timer);
	};
	return {
		cancel,
		ask(text, done) {
			cancel();
			const mine = latest;
			const query = String(text || "").trim();
			if (query.length < minLength) return done([]);
			timer = setTimeout(() => {
				find(query).then(
					(rows) => mine === latest && done(rows),
					() => mine === latest && done([])
				);
			}, pause);
		},
	};
}
