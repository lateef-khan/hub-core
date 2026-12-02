// License: MIT
// The one TanStack Query store of the page (docs/erp-app/frappe-ui-pages.md, "Getting data"), shared by every tool on it: the Item
// Explorer's grid, a form's script and a dialog read the same kept answers. Each bundle that imports this file gets its own
// copy of the code, so the store itself is kept on the page (`globalThis`), made by whichever copy runs first.
//
// - `read(first, method, args, options)`: the answer of a method that changes nothing, kept under
//   `keyOf(first, method, args)`. Two reads of the same key at once make one call.
// - `readOptions(...)`: the same, as options for Vue Query's `useQuery`.
// - `act(method, args, { clears, ...options })`: a call that changes data. After it succeeds, the kept answers of each
//   DocType in `clears` are marked old, and those on screen are read again.
// - `clear(doctype)`: marks a DocType's kept answers old, for a change Hub Core did not make through `act` (a Desk form's save).
import { QueryClient } from "@tanstack/query-core";

import { call } from "./call.js";
import { watchChanges } from "./changes.js";
import { keyOf } from "./keys.js";

// An answer nobody shows is dropped after this long. A read asks the server again each time (`staleTime` 0) unless it names
// a longer `staleTime`; an answer on screen is cleared early by `act` and by the framework's change messages (changes.js).
export const KEEP_MS = 5 * 60 * 1000;

export const DEFAULTS = {
	queries: {
		staleTime: 0,
		gcTime: KEEP_MS,
		// The framework's change messages and `act` clear what changed; a read again on each return to the tab would ask the server
		// for every grid page on screen.
		refetchOnWindowFocus: false,
		// Desk's call already showed the refusal: a retry would show it again.
		retry: false,
	},
};

const STORE = Symbol.for("hub_erp.data.store");

export function sharedClient() {
	if (!globalThis[STORE]) {
		const client = new QueryClient({ defaultOptions: DEFAULTS });
		client.mount();
		watchChanges(client, () => globalThis.frappe?.realtime);
		globalThis[STORE] = client;
	}

	return globalThis[STORE];
}

// `options`: `staleTime` (how long the answer is trusted), and what `call` takes (`silent`, `type`, `freeze`, `btn`).
export function readOptions(first, method, args = {}, options = {}) {
	const { staleTime, ...callOptions } = options;
	return {
		queryKey: keyOf(first, method, args),
		queryFn: ({ signal }) => call(method, args, { ...callOptions, signal }),
		...(staleTime === undefined ? {} : { staleTime }),
	};
}

export function read(first, method, args = {}, options = {}) {
	return sharedClient().fetchQuery(readOptions(first, method, args, options));
}

// `clears` is required: the DocTypes the call may change (an empty list for a call that changes nothing kept).
export async function act(method, args = {}, { clears, ...options } = {}) {
	if (!Array.isArray(clears)) throw new Error(`act("${method}") needs \`clears\`: the DocTypes it changes.`);

	const answer = await call(method, args, options);
	clears.forEach((doctype) => clear(doctype));
	return answer;
}

export function clear(doctype) {
	return sharedClient().invalidateQueries({ queryKey: keyOf(doctype) });
}
