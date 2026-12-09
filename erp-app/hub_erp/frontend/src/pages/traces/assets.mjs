// License: MIT
// The files the Traces page loads besides its script, put next to it by build.mjs: DuckDB-WASM's engines and workers
// (from the npm package), Perspective's viewer (its wasm, from the npm package: the viewer's grid and charts and its
// client, which needs no engine of its own on DuckDB), and the parquet and json add-ons of the same DuckDB version, which
// DuckDB would else fetch from extensions.duckdb.org. The add-ons are kept in this repo (duckdb-ext/ next to this file), so the build needs no third-party
// host and keeps working if that site goes away. The page reads them from the ERP itself (`SET custom_extension_repository`,
// lib/duck.js), so it calls no third party. Each add-on is checked against its SHA-256 here; DuckDB also checks the add-on's
// own signature.
//
// When @duckdb/duckdb-wasm changes version in package.json:
// 1. Find the DuckDB version it holds (`SELECT version()`), and set `DUCKDB` to it.
// 2. Download that version's 4 add-ons, https://extensions.duckdb.org/<version>/<wasm_eh|wasm_mvp>/<parquet|json>.duckdb_extension.wasm,
//    into duckdb-ext/<version>/<wasm_eh|wasm_mvp>/, and delete the old version's folder.
// 3. Set each checksum in `ADD_ONS` to the new file's (`sha256sum`).
import { createHash } from "node:crypto";
import { copyFile, mkdir, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// The DuckDB version inside @duckdb/duckdb-wasm 1.33.1-dev57.0.
const DUCKDB = "v1.5.4";
const ADD_ONS = {
	"wasm_eh/parquet": "4845705bbd69fc9ad52878d96a505c73cae4a6c509822079cc2413e5eb437f95",
	"wasm_eh/json": "993b19f7929cc305b2529c548f2842e8e7a5b112d1c88f31c84798b51901ca16",
	"wasm_mvp/parquet": "b64c255a7f7d06cc234535b2f0ecab345fda91bffff5509d3179004bc13aa19a",
	"wasm_mvp/json": "15a89d3fd0fa3449c0d8981e6cb1ca6be8df4bcaf0dfdd6660c17bcc3bdf0af8",
};
// The engines and workers of the two builds DuckDB picks from (with and without WebAssembly exceptions).
const ENGINE_FILES = ["duckdb-mvp.wasm", "duckdb-eh.wasm", "duckdb-browser-mvp.worker.js", "duckdb-browser-eh.worker.js"];
// Perspective's viewer (components/Explore.vue `init_client`).
const PERSPECTIVE_FILES = ["@perspective-dev/viewer/dist/wasm/perspective-viewer.wasm"];
// The add-ons kept in the repo.
const KEPT = join(dirname(fileURLToPath(import.meta.url)), "duckdb-ext");

export default async function copyAssets(outDir) {
	const require = createRequire(import.meta.url);
	const out = join(outDir, "duckdb");
	const dist = dirname(require.resolve("@duckdb/duckdb-wasm"));
	await mkdir(out, { recursive: true });
	for (const file of ENGINE_FILES) await copyFile(join(dist, file), join(out, file));

	const viewer = join(outDir, "perspective");
	await mkdir(viewer, { recursive: true });
	for (const file of PERSPECTIVE_FILES) await copyFile(require.resolve(file), join(viewer, basename(file)));

	for (const [path, sha256] of Object.entries(ADD_ONS)) {
		const name = join(DUCKDB, `${path}.duckdb_extension.wasm`);
		const kept = join(KEPT, name);
		const got = createHash("sha256").update(await readFile(kept)).digest("hex");
		if (got !== sha256) throw new Error(`${kept}: SHA-256 ${got}, expected ${sha256}`);

		const file = join(out, "ext", name);
		await mkdir(dirname(file), { recursive: true });
		await copyFile(kept, file);
	}
}
