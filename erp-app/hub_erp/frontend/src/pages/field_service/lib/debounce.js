// License: MIT
// Waits for `ms` after the last call, so a search box does not call the server on each key.
export function debounce(fn, ms) {
	let timer = null;
	const run = (...args) => {
		clearTimeout(timer);
		timer = setTimeout(() => fn(...args), ms);
	};
	run.cancel = () => clearTimeout(timer);
	return run;
}
