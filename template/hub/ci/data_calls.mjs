// License: MIT
// The lint guard of the one door to the server (Hub Core's docs/erp-app/frappe-ui-pages.md, "Getting data"). Front-end code
// asks the server only through Hub Core's shared data module (`hub_erp.data`: `call`, `read`, `act`), so this fails on:
// - a store of its own: `new QueryClient`;
// - a direct call: `frappe.call`, `frappe.xcall`, `frappe.db.*`, `$.ajax`, or `fetch(` (`window.fetch`, `globalThis.fetch`).
// Tests and node_modules are not checked, nor any folder named with --skip. A call with a real reason to stay direct (a file
// upload) carries `data-call-ok: <reason>` in a comment on its line, or on a comment line just above it.
// Comments and strings are read as blanks, so a comment that names `frappe.call` is not a call.
// It is part of Hub Core's ops kit: a company gets this same file at hub/ci/data_calls.mjs. It needs node and no packages.
//
//   node data_calls.mjs [--skip <folder>]... <folder>...
//
// Give it at least one folder. Folders are from the current folder, and `./x`, `x/` and `x` are the same folder. Hub Core's
// shared module, its libraries in public/js/lib/ and its built pages are always skipped (a company's folders do not have
// these paths).
import { readFileSync, readdirSync, statSync } from "node:fs";
import { relative, resolve, sep } from "node:path";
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

// The folders it always skips, from Hub Core's erp-app/hub_erp: the shared module, the third-party libraries and the built pages.
export const SKIPS = ["hub_erp/public/js/data", "hub_erp/public/js/lib", "hub_erp/public/frontend"];

// Whether a file (its path from the current folder, with `/`) is front-end code this guard reads: a source file that is not a
// test, not in node_modules and not in one of the `skips` folders.
export function isChecked(path, skips = SKIPS) {
	if (!SOURCE.test(path)) return false;
	if (/(^|\/)(node_modules|__tests__)\//.test(path) || path.endsWith(".test.js")) return false;
	return !skips.some((skip) => path.startsWith(`${skip}/`));
}

// The folders to check and the folders to skip, from the command's arguments, each as `folderPath` gives it.
export function parseArgs(args) {
	const roots = [];
	const skips = [];

	for (let i = 0; i < args.length; i += 1) {
		if (args[i] === "--skip") {
			if (i + 1 >= args.length) throw new Error("--skip needs a folder");
			skips.push(folderPath(args[i + 1]));
			i += 1;
		} else if (args[i].startsWith("-")) {
			throw new Error(`unknown option ${args[i]}`);
		} else {
			roots.push(folderPath(args[i]));
		}
	}

	if (!roots.length) throw new Error("give at least one folder");
	return { roots, skips: [...SKIPS, ...skips] };
}

// A folder's path from the current folder, with `/`: `""` for the current folder itself.
function folderPath(folder) {
	return relative(process.cwd(), resolve(folder)).split(sep).join("/");
}

function isFolder(folder) {
	return statSync(folder || ".", { throwIfNoEntry: false })?.isDirectory() ?? false;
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

function* sourceFiles(folder, skips) {
	for (const entry of readdirSync(folder || ".", { withFileTypes: true })) {
		const path = folder ? `${folder}/${entry.name}` : entry.name;
		if (entry.isDirectory()) {
			if (entry.name !== "node_modules") yield* sourceFiles(path, skips);
		} else if (isChecked(path, skips)) {
			yield path;
		}
	}
}

function main() {
	let roots;
	let skips;
	try {
		({ roots, skips } = parseArgs(process.argv.slice(2)));
	} catch (error) {
		console.error(`data-calls: ${error.message}. Usage: node data_calls.mjs [--skip <folder>]... <folder>...`);
		process.exit(2);
	}

	const missing = roots.find((root) => !isFolder(root));
	if (missing !== undefined) {
		console.error(`data-calls: ${missing || "."} is not a folder`);
		process.exit(2);
	}

	let count = 0;

	for (const root of roots) {
		for (const path of sourceFiles(root, skips)) {
			for (const { line, message } of findDataCalls(readFileSync(path, "utf8"))) {
				console.error(`${path}:${line}: ${message}`);
				count += 1;
			}
		}
	}

	if (count) {
		console.error(`data-calls: ${count} direct server call(s) or store(s). See Hub Core's docs/erp-app/frappe-ui-pages.md, "Getting data".`);
		process.exit(1);
	}

	console.log("data-calls: passed.");
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();
