<!-- License: MIT -->
<!-- Perspective's viewer (`<perspective-viewer>`, with its grid and charts) on the page's DuckDB (lib/perspective.js): the
user picks the table, the groups, the filters, the new columns and the chart. The page shows a view in it (`show`), keeps
what it shows (`save`), and has it ask DuckDB again when the loaded data changed (`redraw`). A click on a row that has a
trace id (a run of the Run list, say) asks the page to open that run. -->
<template>
	<div ref="box" class="hub-explore relative h-full overflow-hidden rounded-lg border border-outline-gray-2" data-explore />
</template>

<script setup>
import { resolve_client } from "@perspective-dev/client/registry";
import { init_client } from "@perspective-dev/viewer";
import "@perspective-dev/viewer-datagrid";
import "@perspective-dev/viewer-charts";
import "@perspective-dev/viewer/themes/pro-light.css";
import { onBeforeUnmount, onMounted, ref } from "vue";

import { traceIdColumn } from "../lib/columns.js";
import { connect } from "../lib/perspective.js";
import "../perspective.css";

const props = defineProps({
	// The page's DuckDB (lib/duck.js), its `runs` and `items` made.
	duck: { type: Object, required: true },
	// The path Perspective's files are served from (assets.mjs), such as /assets/hub_erp/frontend/traces/perspective/.
	assets: { type: String, required: true },
});
// `open-run` gets a `trace_id`; `failure` a message, when Perspective could not start or show a view.
const emit = defineEmits(["open-run", "failure"]);

// Everything Perspective shows resets to this first, so a field the view does not set is not kept from the view before. A
// chart sets its groups to "flat" (no total row), so the rollup modes go back to Perspective's own defaults too.
const EMPTY = {
	settings: false,
	title: null,
	group_by: [],
	split_by: [],
	group_rollup_mode: "rollup",
	split_rollup_mode: "flat",
	sort: [],
	filter: [],
	expressions: {},
	aggregates: {},
	columns_config: {},
	plugin_config: {},
};

const box = ref(null);
let viewer = null;
let served = null;
let left = false;
// Starts once the element is drawn; `show`, `save` and `redraw` wait for it.
let begin;
const started = new Promise((resolve) => (begin = resolve)).then(start);
// `show`, `save` and `redraw` run one after the other, so each one works on the viewer on screen and a redraw keeps the
// view shown last.
let queue = started;

function inTurn(work) {
	const turn = queue.then(() => (left ? undefined : work()));
	queue = turn.catch(() => {});
	return turn;
}

defineExpose({ show, save, redraw });

onMounted(() => {
	begin();
	started.catch((error) => emit("failure", error?.message || String(error)));
});

onBeforeUnmount(async () => {
	left = true;
	viewer?.removeEventListener("perspective-click", clicked);
	await viewer?.delete().catch(() => {});
	await served?.close();
});

async function start() {
	await wasm(props.assets);
	served = await connect((await resolve_client()).glue, props.duck);
	if (left) {
		await served.close();
		return;
	}

	viewer = await newViewer();
}

// A viewer on the page's client, in the box.
async function newViewer() {
	const made = document.createElement("perspective-viewer");
	made.addEventListener("perspective-click", clicked);
	box.value.append(made);
	await made.load(served.client);
	return made;
}

// Shows a view (a starter view's or a saved view's `{ name, config }`), its name on its tab.
function show({ name, config }) {
	return inTurn(() => viewer.restore({ ...EMPTY, ...config, title: name }));
}

// What Perspective shows, to save as a view: its own config, but the theme, the open panel and the tab's name.
function save() {
	return inTurn(async () => {
		const { settings, theme, title, ...config } = await viewer.save();
		return config;
	});
}

// The loaded data changed (`runs` and `items` were made again): Perspective asks DuckDB again for what it shows. A viewer
// keeps its view while its config is the same, so a new viewer takes its place, hidden until it is drawn, and the old one
// lets its view go (DuckDB drops the view's copy).
function redraw() {
	return inTurn(swap);
}

async function swap() {
	const config = await viewer.save();
	const old = viewer;
	const fresh = await newViewer();
	fresh.style.visibility = "hidden";
	try {
		await fresh.restore(config);
		await fresh.flush();
	} catch (error) {
		await fresh.delete().catch(() => {});
		fresh.remove();
		throw error;
	}
	fresh.style.visibility = "";
	viewer = fresh;
	old.removeEventListener("perspective-click", clicked);
	await old.delete().catch(() => {});
	old.remove();
}

function clicked(event) {
	const traceId = event.detail?.row?.[traceIdColumn()];
	if (typeof traceId === "string" && traceId) emit("open-run", traceId);
}
</script>

<script>
// Perspective's viewer wasm is set up once a page load: the page's second visit reuses it.
let ready = null;

function wasm(assets) {
	// data-call-ok: Perspective's viewer file, built next to the page (assets.mjs), is not data from the server.
	ready ??= init_client({ viewer: () => fetch(`${assets}perspective-viewer.wasm`) }).catch((error) => {
		ready = null;
		throw error;
	});
	return ready;
}
</script>
