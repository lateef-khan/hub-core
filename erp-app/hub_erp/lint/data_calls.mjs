// License: MIT
// The lint guard of the one door to the server (docs/erp-app/frappe-ui-pages.md, "Getting data"). Hub Core's front-end code asks the
// server only through the shared data module (hub_erp/public/js/data/: `call`, `read`, `act`), so this fails on:
// - a store of its own: `new QueryClient`;
// - a direct call: `frappe.call`, `frappe.xcall`, `frappe.db.*`, `$.ajax`, or `fetch(` (`window.fetch`, `globalThis.fetch`).
// The shared module itself, tests, the third-party libraries in public/js/lib/ and the built pages are not checked. A call with
// a real reason to stay direct (a file upload) carries `data-call-ok: <reason>` in a comment on its line, or on a comment line just
// above it.
// Comments and strings are read as blanks, so a comment that names `frappe.call` is not a call.
//
//   node lint/data_calls.mjs          (from erp-app/hub_erp; npm run lint)
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const RULES = [
	{ pattern: /\bnew\s+QueryClient\b/g, message: "makes its own store: use sharedClient() of hub_erp/public/js/data/" },
	{ pattern: /\bfrappe\s*\.\s*x?call\b/g, message: "calls the server directly: use hub_erp.data.read / act / call" },
	{ pattern: /\bfrappe\s*\.\s*db\s*\.\s*\w+/g, message: "calls the server directly: use hub_erp.data.read / act" },
	{ pattern: /(?:^|[^\w$.])\$\s*\.\s*ajax\b/g, message: "calls the server directly: use hub_erp.data.call" },
	{ pattern: /(?:^|[^\w$.])fetch\s*\(|\b(?:window|globalThis|self)\s*\.\s*fetch\b/g, message: "calls the server directly: use hub_erp.data.call" },
];

const EXCEPTION = "data-call-ok:";
const SOURCE = /\.(js|mjs|vue|html)$/;

// The folders of Hub Core's front-end code, from erp-app/hub_erp.
export const ROOTS = ["hub_erp", "frontend/src"];

// Whether a file (its path from erp-app/hub_erp, with `/`) is Hub Core front-end code this guard reads.
export function isChecked(path) {
	if (!SOURCE.test(path)) return false;
	if (/(^|\/)(node_modules|__tests__)\//.test(path) || path.endsWith(".test.js")) return false;
	if (path.startsWith("hub_erp/public/js/data/")) return false;
	if (path.startsWith("hub_erp/public/js/lib/") || path.startsWith("hub_erp/public/frontend/")) return false;
	return true;
}

// The findings of one file: `{ line, message }`, one for each direct call or store not marked with `data-call-ok:`.
export function findDataCalls(text) {
	const code = blankCommentsAndStrings(text);
	const lines = text.split("\n");
	const findings = [];

	for (const { pattern, message } of RULES) {
		for (const match of code.matchAll(pattern)) {
			const line = code.slice(0, match.index + match[0].search(/\S/)).split("\n").length;
			if (!isMarked(lines, line)) findings.push({ line, message });
		}
	}

	return findings.sort((a, b) => a.line - b.line);
}

// A call is marked by `data-call-ok:` on its own line, or on a line of comment just above it.
function isMarked(lines, line) {
	const above = lines[line - 2]?.trim() || "";
	return lines[line - 1].includes(EXCEPTION) || (above.startsWith("//") && above.includes(EXCEPTION));
}

// The comments: where each starts, and the text that ends it (a line comment ends before its line break).
const COMMENTS = [
	{ start: "//", end: "\n", keepEnd: true },
	{ start: "/*", end: "*/" },
	{ start: "<!--", end: "-->" },
];
const QUOTES = new Set(['"', "'", "`"]);

// The text with each comment and string turned into spaces, line breaks kept, so a match's line is the source's line.
function blankCommentsAndStrings(text) {
	let out = "";
	let i = 0;

	while (i < text.length) {
		const end = blankEnd(text, i);
		if (end === i) {
			out += text[i];
			i += 1;
			continue;
		}

		out += text.slice(i, end).replace(/[^\n]/g, " ");
		i = end;
	}

	return out;
}

// Where the comment or string that starts at `i` ends, or `i` when none starts there.
function blankEnd(text, i) {
	const comment = COMMENTS.find(({ start }) => text.startsWith(start, i));
	if (comment) {
		const found = text.indexOf(comment.end, i + comment.start.length);
		if (found === -1) return text.length;
		return comment.keepEnd ? found : found + comment.end.length;
	}

	return QUOTES.has(text[i]) ? stringEnd(text, i) : i;
}

// The end of the string that starts at `i`: its closing quote, or the line's end for a quote that is not closed on its line.
function stringEnd(text, i) {
	const quote = text[i];
	// A template string may run over lines; a quoted one ends at its line's end.
	const ends = quote === "`" ? [quote] : [quote, "\n"];
	let end = i + 1;
	while (end < text.length && !ends.includes(text[end])) {
		end += text[end] === "\\" ? 2 : 1;
	}

	return Math.min(end + 1, text.length);
}

function* sourceFiles(base, folder) {
	for (const entry of readdirSync(join(base, folder), { withFileTypes: true })) {
		const path = `${folder}/${entry.name}`;
		if (entry.isDirectory()) {
			if (entry.name !== "node_modules") yield* sourceFiles(base, path);
		} else if (isChecked(path)) {
			yield path;
		}
	}
}

function main() {
	const base = join(dirname(fileURLToPath(import.meta.url)), "..");
	let count = 0;

	for (const root of ROOTS) {
		for (const path of sourceFiles(base, root)) {
			for (const { line, message } of findDataCalls(readFileSync(join(base, path), "utf8"))) {
				console.error(`${relative(process.cwd(), join(base, path))}:${line}: ${message}`);
				count += 1;
			}
		}
	}

	if (count) {
		console.error(`data-calls: ${count} direct server call(s) or store(s). See docs/erp-app/frappe-ui-pages.md, "Getting data".`);
		process.exit(1);
	}

	console.log("data-calls: passed.");
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();
