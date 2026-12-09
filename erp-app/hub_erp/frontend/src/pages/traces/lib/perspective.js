// License: MIT
// Perspective (https://perspective-dev.github.io, Apache-2.0) on the page's own DuckDB (docs/erp-app/traces-page.md): its
// DuckDB server (`DuckDBHandler`) runs each view the user builds as SQL on a connection of its own to the page's engine, so
// the bundle holds one DuckDB and the page's day-file loading stays as it is. This file narrows that server to the page:
// it lists only `runs`, `items` and `range_spans` (lib/duck.js), with their columns named in words (lib/columns.js), and its
// aggregate menu also has the median and the 95th percentile.
import { DuckDBHandler } from "@perspective-dev/client/virtual_servers/duckdb";

import { ITEMS, RUNS, SPANS, shownViews } from "./columns.js";

// The tables Perspective lists. The others (`day_spans`, `live_spans`, `spans`, `entries`, and `runs`, `items` and
// `range_spans` themselves) are how the page holds what it loaded.
const LISTED = [RUNS, ITEMS, SPANS];

// Aggregates of a number column that DuckDB's server does not list. Perspective writes the name into its SQL, so each is a
// DuckDB function: `median` is DuckDB's own, `p95` the macro below.
const MORE_AGGREGATES = ["median", "p95"];
const MACROS = ["CREATE OR REPLACE MACRO p95(x) AS quantile_cont(x, 0.95)"];

class TracesHandler extends DuckDBHandler {
	getFeatures() {
		const features = super.getFeatures();
		for (const type of ["integer", "float"]) features.aggregates[type] = [...features.aggregates[type], ...MORE_AGGREGATES];
		return features;
	}

	async getHostedTables() {
		const hosted = await super.getHostedTables();
		return LISTED.filter((name) => hosted.includes(name));
	}
}

// A Perspective `Client` on the page's DuckDB (lib/duck.js `Duck`, its views made), and how to let it go. `glue` is Perspective's set-up wasm
// module: in the page the viewer's (`resolve_client()` after the viewer's `init_client`), in a test the Node build's. The
// server runs on this thread and sends its SQL to DuckDB's worker, so no Perspective engine of its own is loaded.
export async function connect(glue, duck) {
	const conn = await duck.db.connect();
	for (const statement of [...MACROS, ...shownViews()]) await conn.query(statement);
	// Perspective's DuckDB server asks for this order of empty values, so its sorts match its own engine's.
	await conn.query("SET default_null_order = 'NULLS_FIRST_ON_ASC_LAST_ON_DESC'");

	const server = new glue.VirtualServer(new TracesHandler(conn, glue));
	const client = new glue.Client(async (request) => client.handle_response(await server.handleRequest(request)));
	return {
		client,
		// The page may have stopped DuckDB's worker first, when it is left: its connection is then gone with it.
		close: async () => {
			client.free();
			server.free();
			try {
				await conn.close();
			} catch {
				// Gone already.
			}
		},
	};
}
