// License: MIT
// Desk's own translation function, `__`, when the page runs in Desk; the text itself otherwise (a test).
export function __(text, args) {
	return typeof globalThis.__ === "function" ? globalThis.__(text, args) : text;
}
