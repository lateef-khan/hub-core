// License: MIT
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// The guard is in the ops kit, so a company gets the same file at hub/ci/data_calls.mjs.
import { findDataCalls, isChecked } from "../../../template/hub/ci/data_calls.mjs";

const GUARD = join(dirname(fileURLToPath(import.meta.url)), "../../../template/hub/ci/data_calls.mjs");

// Runs the guard as a company's CI does: plain node, in the folder `files` (path -> text) are written to.
function runGuard(files, args) {
	const folder = mkdtempSync(join(tmpdir(), "data-calls-"));
	for (const [path, text] of Object.entries(files)) {
		mkdirSync(dirname(join(folder, path)), { recursive: true });
		writeFileSync(join(folder, path), text);
	}

	return spawnSync(process.execPath, [GUARD, ...args], { cwd: folder, encoding: "utf8" });
}

const lines = (text) => findDataCalls(text).map((finding) => finding.line);

describe("the data call guard", () => {
	it("finds each direct call and own store, on its line", () => {
		const source = [
			"const a = frappe.xcall('hub_erp.x', {});",
			"frappe.call({ method: 'hub_erp.y' });",
			"frappe.db.get_value('BOM', name, 'item');",
			"const client = new QueryClient();",
			"fetch('/api/method/hub_erp.z');",
			"window.fetch(url);",
			"$.ajax({ url });",
		].join("\n");

		expect(lines(source)).toEqual([1, 2, 3, 4, 5, 6, 7]);
	});

	it("finds a call written over two lines on the line of `frappe`", () => {
		expect(lines("const x = 1;\nreturn frappe\n\t.xcall('hub_erp.x')\n\t.then(show);")).toEqual([2]);
	});

	it("does not take a comment, a string or another object's fetch for a call", () => {
		const source = [
			"// as the framework's frappe.call does",
			"/* new QueryClient() */",
			"const text = 'frappe.xcall';",
			"const doc = `fetch(${url})`;",
			"Promise.resolve(options.fetch(codes));",
			"hub_erp.data.read('Item', 'hub_erp.x');",
		].join("\n");

		expect(lines(source)).toEqual([]);
	});

	it("lets a call marked data-call-ok on its line or the line above stay", () => {
		const source = [
			"// data-call-ok: a file goes up as a form",
			"const response = await window.fetch(url, { body });",
			"frappe.call = wrap; // data-call-ok: wraps another app's calls",
			"frappe.xcall('hub_erp.x');",
		].join("\n");

		expect(lines(source)).toEqual([4]);
	});

	it("reads Hub Core's front-end code, and not the shared module, tests, libraries or built pages", () => {
		expect(isChecked("hub_erp/public/js/task.js")).toBe(true);
		expect(isChecked("hub_erp/hub_erp/page/item_explorer/item_explorer.js")).toBe(true);
		expect(isChecked("hub_erp/public/js/item_explorer/ItemExplorer.vue")).toBe(true);
		expect(isChecked("frontend/src/pages/field_service/lib/page_options.js")).toBe(true);

		expect(isChecked("hub_erp/public/js/data/call.js")).toBe(false);
		expect(isChecked("hub_erp/public/js/__tests__/task.test.js")).toBe(false);
		expect(isChecked("frontend/src/pages/field_service/lib/page_options.test.js")).toBe(false);
		expect(isChecked("hub_erp/public/js/lib/leaflet_heat/leaflet-heat.js")).toBe(false);
		expect(isChecked("hub_erp/public/frontend/field_service/field_service.js")).toBe(false);
		expect(isChecked("hub_erp/hub_erp/doctype/rma/rma.py")).toBe(false);
	});

	it("checks the folders it is given and leaves out each --skip folder", () => {
		const files = {
			"my_app/public/js/page.js": "const a = 1;\nfrappe.call({ method: 'my_app.x' });\n",
			"my_app/public/built/page.js": "frappe.call({ method: 'my_app.x' });\n",
			"other/page.js": "frappe.call({ method: 'my_app.x' });\n",
		};

		const result = runGuard(files, ["--skip", "my_app/public/built/", "my_app/"]);

		expect(result.status).toBe(1);
		expect(result.stderr).toContain("my_app/public/js/page.js:2: calls the server directly");
		expect(result.stderr).not.toContain("built");
		expect(result.stderr).not.toContain("other/");
	});

	it("matches a --skip to a folder however the two are written", () => {
		const files = {
			"my_app/public/js/page.js": "frappe.call({ method: 'my_app.x' });\n",
			"my_app/public/built/page.js": "frappe.call({ method: 'my_app.x' });\n",
		};

		for (const args of [
			["--skip", "my_app/public/built", "."],
			["--skip", "my_app/public/built", "./"],
			["--skip", "./my_app/public/built/", "my_app"],
			["--skip", "my_app/public/built", "./my_app/"],
		]) {
			const result = runGuard(files, args);

			expect(result.status).toBe(1);
			expect(result.stderr).toContain("my_app/public/js/page.js:1: calls the server directly");
			expect(result.stderr).not.toContain("built");
		}
	});

	it("stops with a usage error when it is given no folder, or a folder that is not there", () => {
		const files = { "my_app/page.js": "const a = 1;\n" };

		const none = runGuard(files, ["--skip", "my_app/built"]);
		expect(none.status).toBe(2);
		expect(none.stderr).toContain("give at least one folder");

		const missing = runGuard(files, ["my_app", "my_ap"]);
		expect(missing.status).toBe(2);
		expect(missing.stderr).toContain("data-calls: my_ap is not a folder");
	});

	it("passes when the folders it is given have no unmarked call", () => {
		const files = { "my_app/page.js": "// data-call-ok: a file goes up as a form\nfetch(url, { body });\n" };

		const result = runGuard(files, ["my_app"]);

		expect(result.status).toBe(0);
		expect(result.stdout).toContain("data-calls: passed.");
	});
});
