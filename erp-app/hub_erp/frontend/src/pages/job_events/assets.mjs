// License: MIT
// The files the Job Events page loads besides its script, put next to it by build.mjs: DuckDB-WASM's engines and workers
// (from the npm package), and the parquet and json add-ons of the same DuckDB version, which DuckDB would else fetch from
// extensions.duckdb.org. The page reads them from the ERP itself (`SET custom_extension_repository`, lib/duck.js), so it
// calls no third party. Each add-on is checked against its SHA-256 here; DuckDB also checks the add-on's own signature.
//
// When @duckdb/duckdb-wasm changes version in package.json, change `DUCKDB` to the DuckDB version it holds
// (`SELECT version()`), and the checksums to those of that version's add-ons.
import { createHash } from "node:crypto";
import { copyFile, mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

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

export default async function copyAssets(outDir) {
	const out = join(outDir, "duckdb");
	const dist = dirname(createRequire(import.meta.url).resolve("@duckdb/duckdb-wasm"));
	await mkdir(out, { recursive: true });
	for (const file of ENGINE_FILES) await copyFile(join(dist, file), join(out, file));

	for (const [path, sha256] of Object.entries(ADD_ONS)) {
		const url = `https://extensions.duckdb.org/${DUCKDB}/${path}.duckdb_extension.wasm`;
		// data-call-ok: the build downloads DuckDB's add-ons; it is not a call of the ERP.
		const response = await fetch(url);
		if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);

		const bytes = Buffer.from(await response.arrayBuffer());
		const got = createHash("sha256").update(bytes).digest("hex");
		if (got !== sha256) throw new Error(`${url}: SHA-256 ${got}, expected ${sha256}`);

		const file = join(out, "ext", DUCKDB, `${path}.duckdb_extension.wasm`);
		await mkdir(dirname(file), { recursive: true });
		await writeFile(file, bytes);
	}
}
