// License: MIT
// The callouts the hotspot editor is changing, with undo and redo. A spot is `{key, callout_number, x, y, w, h, anchors,
// checked, source}`. Every change makes a new list that shares the spots it did not touch, so undo is a step back to the
// list before. Plain code, no DOM.
import { calloutKey } from "./callouts.js";

// How many steps back undo goes.
export const HISTORY = 200;
// Where a callout the editor made says it came from (the field is read only in the form).
export const EDITOR_SOURCE = "Editor";

/** `initial`: the spots to start from. Returns the store: `get()`, `find(key)`, `add(fields)`, `update(key, patch)`,
 * `remove(key)`, `undo()`, `redo()`, `canUndo()`, `canRedo()`, `reset(spots)` (new spots, no history) and
 * `subscribe(fn)` (called with the spots after every change, and the unsubscribe). */
export function createStore(initial) {
	let spots = initial;
	let past = [];
	let future = [];
	let made = 0;
	const listeners = new Set();
	const notify = () => listeners.forEach((fn) => fn(spots));

	function commit(next) {
		past.push(spots);
		if (past.length > HISTORY) past.shift();
		future = [];
		spots = next;
		notify();
	}

	return {
		get: () => spots,
		find: (key) => spots.find((spot) => spot.key === key),
		/** Adds a spot at the end with a new key (checked, from the editor, no number unless `fields` has one). Returns it. */
		add(fields) {
			const spot = { callout_number: "", anchors: null, checked: 1, source: EDITOR_SOURCE, ...fields, key: `new${++made}` };
			spot.callout_number = calloutKey(spot.callout_number);
			commit([...spots, spot]);
			return spot;
		},
		/** Changes the spot `key` by `patch`. Nothing happens, and nothing is added to the history, when the patch changes no value. */
		update(key, patch) {
			const old = spots.find((spot) => spot.key === key);
			if (!old) return null;
			const next = { ...old, ...patch, key };
			if ("callout_number" in patch) next.callout_number = calloutKey(patch.callout_number);
			if (Object.keys(next).every((name) => next[name] === old[name])) return old;
			commit(spots.map((spot) => (spot === old ? next : spot)));
			return next;
		},
		remove(key) {
			if (spots.some((spot) => spot.key === key)) commit(spots.filter((spot) => spot.key !== key));
		},
		undo() {
			if (!past.length) return false;
			future.push(spots);
			spots = past.pop();
			notify();
			return true;
		},
		redo() {
			if (!future.length) return false;
			past.push(spots);
			spots = future.pop();
			notify();
			return true;
		},
		canUndo: () => past.length > 0,
		canRedo: () => future.length > 0,
		reset(next) {
			spots = next;
			past = [];
			future = [];
			notify();
		},
		subscribe(fn) {
			listeners.add(fn);
			return () => listeners.delete(fn);
		},
	};
}
