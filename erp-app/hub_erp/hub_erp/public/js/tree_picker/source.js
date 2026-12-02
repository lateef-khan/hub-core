// License: MIT
// Where the tree picker's rows come from: the server's `hub_erp.tree_picker.api.rows`, through the shared data module
// (public/js/data/, docs/erp-app/frappe-ui-pages.md "Getting data"). `field` is the field's `{doctype, filters, reference_doctype}`.
//
// Every answer is kept in the page's one store under a key whose first part is the tree's DocType, so a save of that
// DocType anywhere (the framework's `list_update`, or "Create a new ...") clears it, and two fields with the same filters share it.
// The calls are silent: a failure shows in the list ("Could not load the list"), not in a framework dialog.
import { keyOf, read, sharedClient } from "../data/index.js";

export const METHOD = "hub_erp.tree_picker.api.rows";
// How long a page of a level is trusted with no new call. A change to the tree clears it at once.
export const PAGE_KEEP_MS = 60 * 1000;
// The wait after the last letter before a search is sent, so typing "warehouse" sends one search, not nine.
export const SEARCH_DELAY_MS = 150;

export function createSource(field) {
	const ask = (args, options = {}) => read(field.doctype, METHOD, { ...field, ...args }, { silent: true, ...options });

	return {
		// One page of a level (`parent` "": the top level): `{rows, next}`.
		page: (parent, start = 0) => ask({ parent: parent ?? "", start }, { staleTime: PAGE_KEEP_MS }),
		// The rows the search engine finds for `text`, and the groups above them.
		search: (text) => ask({ txt: text }).then((answer) => answer.rows),
		// Stops the call of the search for `text`, if it is still on its way (its promise rejects).
		stopSearch: (text) =>
			sharedClient().cancelQueries({ queryKey: keyOf(field.doctype, METHOD, { ...field, txt: text }), exact: true }),
	};
}

// Runs `run(text)` for the last text only, `delay` ms after the last letter. A search still on its way when a newer one
// starts is stopped (`cancel(text)`), and its answer is never shown. `onResult(text, rows)` gets the answer, `onError(error)`
// a failure.
export function createSearcher({ run, cancel, onResult, onError = () => {}, delay = SEARCH_DELAY_MS }) {
	let timer = null;
	let asked = null;

	const stop = () => {
		clearTimeout(timer);
		timer = null;
		if (asked !== null) cancel(asked);
		asked = null;
	};

	return {
		search(text) {
			stop();
			timer = setTimeout(() => {
				asked = text;
				run(text).then(
					(rows) => {
						if (asked !== text) return;

						asked = null;
						onResult(text, rows);
					},
					(error) => {
						if (asked !== text) return;

						asked = null;
						onError(error);
					}
				);
			}, delay);
		},
		stop,
	};
}
