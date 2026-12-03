// License: MIT
// Desk's own translation function, `__`, when the page runs in Desk; otherwise (a test) the text with its values put in for
// {0}, {1}, as Desk's does.
export function __(text, args) {
	if (typeof globalThis.__ === "function") return globalThis.__(text, args);

	return args ? text.replace(/\{(\d+)\}/g, (found, index) => (index in args ? String(args[index]) : found)) : text;
}
