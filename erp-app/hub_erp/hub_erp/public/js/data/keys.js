// License: MIT
// The one rule for the name (key) of a kept answer (docs/erp-app/frappe-ui-pages.md, "Getting data"): `[first, method, ...rest]`.
// `first` is the DocType the answer is about ("Item"), so a change to that DocType clears it, or a fixed name that starts
// with `hub:` for an answer that is about no one DocType ("hub:boot"). Two screens that ask the same method with the same
// arguments under the same first part share one answer. Every key is made by `keyOf`, so a key that breaks the rule throws.

export const FIXED_PREFIX = "hub:";

// The framework's rule for a DocType's name (letters, numbers, spaces, underscores and hyphens), with the capital first letter every
// DocType has, so a page's own name ("item-explorer") is not taken for one.
const DOCTYPE_NAME = /^\p{Lu}[\p{L}\p{N} _-]*$/u;
const FIXED_NAME = /^hub:[a-z0-9][a-z0-9_.-]*$/;

// A key: `first` (a DocType or a `hub:` name), then the method and what else tells two answers apart.
export function keyOf(first, ...rest) {
	if (typeof first !== "string" || !(DOCTYPE_NAME.test(first) || FIXED_NAME.test(first))) {
		throw new Error(`A data key starts with a DocType or a "${FIXED_PREFIX}" name, not ${JSON.stringify(first)}.`);
	}

	return [first, ...rest];
}

// The DocType a key is about, or null for a `hub:` name (and for what is not a key of `keyOf`).
export function doctypeOf(key) {
	const first = Array.isArray(key) ? key[0] : undefined;
	return typeof first === "string" && DOCTYPE_NAME.test(first) ? first : null;
}
