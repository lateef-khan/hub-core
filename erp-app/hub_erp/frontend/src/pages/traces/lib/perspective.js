// License: MIT
import { DuckDBHandler } from "@perspective-dev/client/virtual_servers/duckdb";

import { ITEMS, RUNS, SPANS, shownViews } from "./columns.js";

const LISTED = [RUNS, ITEMS, SPANS];

const MORE_AGGREGATES = ["median", "p95"];
const MACROS = ["CREATE OR REPLACE MACRO p95(x) AS quantile_cont(x, 0.95)"];

const MSG_ID = 1;
const ENTITY_ID = 2;
const REMOVE_HOSTED_TABLES_UPDATE = 37;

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

export async function connect(glue, duck) {
	const conn = await duck.db.connect();
	for (const statement of [...MACROS, ...shownViews()]) await conn.query(statement);
	await conn.query("SET default_null_order = 'NULLS_FIRST_ON_ASC_LAST_ON_DESC'");

	const server = new glue.VirtualServer(new TracesHandler(conn, glue));
	const answer = async (request) => removeHostedTablesUpdateAnswer(new Uint8Array(request)) ?? (await server.handleRequest(request));
	const client = new glue.Client(async (request) => client.handle_response(await answer(request)));
	return {
		client,
		close: async () => {
			client.free();
			server.free();
			try {
				await conn.close();
			} catch {
				return;
			}
		},
	};
}

function removeHostedTablesUpdateAnswer(request) {
	const fields = protoFields(request);
	if (!fields?.has(REMOVE_HOSTED_TABLES_UPDATE)) return null;

	const entityId = fields.get(ENTITY_ID) ?? new Uint8Array();
	return Uint8Array.from([
		...tag(MSG_ID, 0),
		...varint(fields.get(MSG_ID) ?? 0),
		...tag(ENTITY_ID, 2),
		...varint(entityId.length),
		...entityId,
		...tag(REMOVE_HOSTED_TABLES_UPDATE, 2),
		...varint(0),
	]);
}

function protoFields(bytes) {
	const fields = new Map();
	let at = 0;
	while (at < bytes.length) {
		const [key, afterKey] = readVarint(bytes, at);
		if (afterKey === null) return null;
		const read = readField(bytes, afterKey, key % 8);
		if (read === null) return null;
		const [value, next] = read;
		if (value !== undefined) fields.set(Math.floor(key / 8), value);
		at = next;
	}
	return at === bytes.length ? fields : null;
}

function readField(bytes, at, wire) {
	if (wire === 0) return readVarintField(bytes, at);
	if (wire === 2) return readBytesField(bytes, at);
	if (wire === 1) return [undefined, at + 8];
	if (wire === 5) return [undefined, at + 4];
	return null;
}

function readVarintField(bytes, at) {
	const [value, next] = readVarint(bytes, at);
	return next === null ? null : [value, next];
}

function readBytesField(bytes, at) {
	const [length, next] = readVarint(bytes, at);
	if (next === null || next + length > bytes.length) return null;
	return [bytes.subarray(next, next + length), next + length];
}

function readVarint(bytes, start) {
	let value = 0;
	for (let at = start, shift = 0; at < bytes.length && shift < 64; at++, shift += 7) {
		value += (bytes[at] & 0x7f) * 2 ** shift;
		if (!(bytes[at] & 0x80)) return [value, at + 1];
	}
	return [0, null];
}

function tag(field, wire) {
	return varint(field * 8 + wire);
}

function varint(value) {
	const bytes = [];
	let rest = value;
	while (rest >= 0x80) {
		bytes.push((rest % 0x80) | 0x80);
		rest = Math.floor(rest / 0x80);
	}
	bytes.push(rest);
	return bytes;
}
