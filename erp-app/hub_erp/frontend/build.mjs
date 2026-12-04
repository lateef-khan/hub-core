// License: MIT
// Builds every app of src/pages/ (a folder with a main.js) into hub_erp/public/frontend/<page>/<page>.js and <page>.css, one
// classic script and one stylesheet each, which Desk loads with `frappe.require`: a Desk page of that name, or a form's script
// for a part of the form (coverage_list). git ignores the output.
// The framework's `bench build` runs it through ../package.json "build". `node build.mjs field_service` builds only the pages named.
//
// A page that loads more files than its script (Job Events: DuckDB's engine and add-ons) has a src/pages/<page>/assets.mjs, whose
// default export is run with the page's output folder after the page is built. A page that replaces a module in its own build
// (Ask AI: mermaid) has a src/pages/<page>/aliases.mjs, whose default export is added to Vite's `resolve.alias`.
//
// To add a page: make src/pages/<page>/main.js (see field_service/main.js), and a Desk page that loads
// /assets/hub_erp/frontend/<page>/<page>.js. Nothing in this file or in tailwind.config.js changes.
import vue from "@vitejs/plugin-vue";
import frappeui from "frappe-ui/vite";
import { existsSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { build } from "vite";

const root = dirname(fileURLToPath(import.meta.url));
const pagesDir = join(root, "src", "pages");

const all = readdirSync(pagesDir, { withFileTypes: true })
	.filter((entry) => entry.isDirectory() && existsSync(join(pagesDir, entry.name, "main.js")))
	.map((entry) => entry.name);
const wanted = process.argv.slice(2);
const unknown = wanted.filter((name) => !all.includes(name));
if (unknown.length) throw new Error(`No page ${unknown.join(", ")} in src/pages/ (it has ${all.join(", ")}).`);

// One build for each page: a classic script has one entry.
for (const page of wanted.length ? wanted : all) {
	const outDir = join(root, "..", "hub_erp", "public", "frontend", page);
	const aliases = join(pagesDir, page, "aliases.mjs");
	const alias = existsSync(aliases) ? (await import(pathToFileURL(aliases).href)).default : {};
	await build({
		root,
		configFile: false,
		plugins: [
			// Only what a Desk page needs: no dev proxy, no Jinja boot data, no build config of a standalone frontend.
			frappeui({ frappeProxy: false, jinjaBootData: false, buildConfig: false, codeLanguages: true }),
			vue(),
		],
		// The shared list (hub_erp/public/js/virtual_list/) is outside this package: its Vue and TanStack Virtual are this package's.
		resolve: { dedupe: ["vue", "@tanstack/vue-virtual"], alias },
		define: { "process.env.NODE_ENV": '"production"' },
		build: {
			outDir,
			emptyOutDir: true,
			lib: { entry: join(pagesDir, page, "main.js"), formats: ["iife"], name: `hubErp_${page}`, fileName: () => `${page}.js`, cssFileName: page },
		},
	});

	const assets = join(pagesDir, page, "assets.mjs");
	if (existsSync(assets)) await (await import(pathToFileURL(assets).href)).default(outDir);
}
