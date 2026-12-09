<!-- License: MIT -->
<!-- The Traces page (docs/erp-app/traces-page.md): the traces of a date range, from the site's day files and the spans
not shipped yet, as one set, shown in Perspective (components/Explore.vue). On top: the date range, the Views menu, the
browser's cache and Refresh. A trace opens in a drawer at the side. A wide range shows what is loaded and keeps loading. -->
<template>
	<!-- The page keeps the drawer's room free only when it is wide enough to keep a usable width beside it (it is not when the
	Ask AI panel is open beside it); when it is narrower, the drawer covers its right side. -->
	<div class="[container-type:inline-size]">
		<div class="flex flex-col gap-4 pb-8 pt-4" :class="selected ? '[@container(min-width:60rem)]:pr-[28rem]' : ''">
			<div class="flex flex-wrap items-center gap-2">
				<RangePicker :range="range" :today="today" @range="setRange" />
				<span class="flex-1" />
				<Badge v-if="openView" theme="blue" size="lg" data-open-view>
					{{ __("View: {0}", [openView.name]) }}
					<button type="button" class="ml-1" :aria-label="__('Leave the view')" @click="leaveView">✕</button>
				</Badge>
				<ViewsMenu :starters="starters" :views="viewList" :can-save="Boolean(duck)" @open="chooseView" @rename="renameView" @remove="removeView" @new="startSave" />
				<Badge v-if="cacheBytes !== null" theme="gray" :label="__('Cache {0} of {1}', [megabytes(cacheBytes), megabytes(CACHE_CAP)])" />
				<Button icon-left="lucide-refresh-cw" :label="__('Refresh')" :loading="loading" @click="load" />
			</div>

			<Alert v-if="failure" theme="red" :title="failure" />
			<Alert v-if="noBucket" theme="amber" :title="__('This site has no bucket, so only the traces of the last 2 days, not shipped yet, are here.')" />
			<Alert
				v-if="failedDays.length"
				theme="red"
				:title="__('{0} day files could not be downloaded, so their traces are missing.', [failedDays.length])"
				:primary-action="{ label: __('Try again'), onClick: load }"
			/>
			<Alert
				v-if="stopped"
				theme="amber"
				:title="__('Loading stopped: {0} of {1} days are loaded.', [progress.days, progress.totalDays])"
				:primary-action="{ label: __('Load again'), onClick: load }"
			/>
			<Alert v-if="truncated" theme="amber" :title="__('Cut at 20 MB: only the oldest traces not shipped yet came. The newest are missing until tonight\'s ship.')" />

			<div v-if="partial && loading && progress.chunks > 1" class="rounded-lg border border-outline-gray-2 p-3" data-load-strip>
				<div class="flex items-center gap-2 text-sm">
					<Badge theme="blue" :label="__('Loading')" />
					<span class="text-ink-gray-8">
						{{ __("Part {0} of {1} · {2} of {3} days", [Math.min(progress.chunk + 1, progress.chunks), progress.chunks, progress.days, progress.totalDays]) }}
					</span>
					<span class="text-ink-gray-5">{{ __("{0} from this browser", [progress.fromCache]) }}</span>
					<span class="flex-1" />
					<Button variant="ghost" :label="__('Stop')" @click="stop" />
				</div>
				<div class="mt-2 flex gap-1">
					<span
						v-for="part in progress.chunks"
						:key="part"
						class="h-1.5 flex-1 rounded"
						:class="part <= progress.chunk ? 'bg-surface-gray-7' : 'bg-surface-gray-2'"
					/>
				</div>
			</div>

			<div class="h-[calc(100vh-12rem)] min-h-[30rem]">
				<Explore
					v-if="duck"
					ref="explore"
					:duck="duck"
					:assets="`${host.assets}perspective/`"
					@open-run="open"
					@failure="(message) => (failure = __('Perspective could not start in this browser: {0}', [message]))"
				/>
			</div>

			<RunDrawer v-if="selected" :run="selected" :spans="selectedSpans" @close="close" @error-log="(traceId) => host.openErrorLog(traceId)" />

			<SaveView v-if="saving" :current="savedOpen" :views="viewList" :error="saveError" @save="saveView" @close="saving = false" />
		</div>
	</div>
</template>

<script setup>
import { Alert, Badge, Button } from "frappe-ui";
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from "vue";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import Explore from "./components/Explore.vue";
import RangePicker from "./components/RangePicker.vue";
import RunDrawer from "./components/RunDrawer.vue";
import SaveView from "./components/SaveView.vue";
import ViewsMenu from "./components/ViewsMenu.vue";
import { CACHE_CAP, openDayCache, opfsStore } from "./lib/day_cache.js";
import { download } from "./lib/download.js";
import { startDuck } from "./lib/duck.js";
import { megabytes } from "./lib/format.js";
import { loadRange } from "./lib/load.js";
import { firstRange, presetRange, rememberRange, utcDay } from "./lib/range.js";
import { ERP_ROWS, ITEM_FIELDS, erpViews, fixedViews, itemViews } from "./lib/starter_views.js";
import { browserViews } from "./lib/views.js";

defineProps({ route: { type: Array, default: () => [] } });

const host = useHost();

const today = utcDay(host.now());
const range = ref(firstRange(host.storage, host.now()));

const loading = ref(false);
const failure = ref("");
const noBucket = ref(false);
const truncated = ref(false);
const failedDays = ref([]);
const progress = ref(null);
const cacheBytes = ref(null);

const selected = ref(null);
const selectedSpans = ref([]);
// The trace id of the newest row clicked: an answer for an older click is dropped.
let opening = null;

// The views: the starter views (the fixed ones, the ERP's when ERP rows are loaded, then one for each child span field the
// loaded data has), the saved ones, and the one open, if any.
const views = browserViews(host.storage, host.site, host.user);
const starters = ref(fixedViews());
const viewList = ref([]);
const openView = ref(null);
// The view left open last time, by its id: an item view is found only once the data is loaded.
let lastOpen = null;
const saving = ref(false);
const saveError = ref("");

const duck = shallowRef(null);
const explore = ref(null);
let cache = null;
let running = null;
// Set once the page is taken down: an engine that finishes starting after that is stopped at once.
let left = false;
// The "not permitted" screen is shown once, though both calls are refused.
let refused = false;
// Perspective shows its first view once the first data is loaded; after that it is drawn again.
let shown = false;
// A drawing on its way, and whether the data changed again since it began.
let drawing = null;
let again = false;

const partial = computed(() => Boolean(progress.value && !progress.value.done));
const stopped = computed(() => partial.value && !loading.value);
// The saved view open, which Save view can save changes to (a starter view is not changed).
const savedOpen = computed(() => viewList.value.find((view) => view.id === openView.value?.id) ?? null);

onMounted(async () => {
	window.addEventListener("keydown", closeOnEscape);
	try {
		cache = await openCache();
		const started = await (host.startDuck ?? startDuck)(`${host.assets}duckdb/`);
		if (left) {
			started.close();
			return;
		}
		// Perspective lists the tables when it starts: they are made, empty, before it does.
		await started.freshRuns();
		duck.value = started;
		viewList.value = await views.list();
		lastOpen = await views.lastOpen();
	} catch (error) {
		failure.value = __("The page could not start its query engine in this browser: {0}", [error?.message || error]);
		return;
	}
	await load();
});

onBeforeUnmount(() => {
	left = true;
	window.removeEventListener("keydown", closeOnEscape);
	running?.abort();
	duck.value?.close();
});

// Loads the range again, from the start: the day files (most from the browser's cache) and the spans not shipped yet.
async function load() {
	if (!duck.value) return;

	running?.abort();
	const stopper = new AbortController();
	running = stopper;
	loading.value = true;
	failure.value = "";
	failedDays.value = [];
	truncated.value = false;
	noBucket.value = false;
	progress.value = null;
	close();

	try {
		const done = await loadRange({
			ask: (from_date, to_date) => ask("get_day_links", { from_date, to_date }),
			askLive: () => ask("get_live_events", {}),
			download: host.download ?? download,
			cache,
			duck: duck.value,
			from: range.value.from,
			to: range.value.to,
			signal: stopper.signal,
			onChange: (now) => {
				progress.value = now;
				return refresh();
			},
		});
		if (stopper.signal.aborted) return;

		noBucket.value = !done.hasBucket;
		truncated.value = done.truncated;
		failedDays.value = done.failedDays;
	} catch (error) {
		if (stopper.signal.aborted || error?.handled) return;
		failure.value = error?.message || __("The traces could not be loaded.");
	} finally {
		// The one drawing after the load (lib/load.js asks for none after its last step).
		if (running === stopper && !left) {
			loading.value = false;
			if (progress.value && !stopper.signal.aborted) progress.value = { ...progress.value, done: true };
			cacheBytes.value = cache ? await cache.usage() : null;
			await refresh();
		}
	}
}

function stop() {
	running?.abort();
}

// A call of the page's API. A refusal for the user's roles hands the page to the framework's own "not permitted" screen.
async function ask(method, args) {
	try {
		return await host.call(method, args);
	} catch (error) {
		if (error?.exc_type === "PermissionError") {
			running?.abort();
			if (!refused) host.notPermitted();
			refused = true;
			error.handled = true;
		}
		throw error;
	}
}

// Draws again what is loaded. A change while a drawing is on its way gets one more drawing after it, not one each.
function refresh() {
	if (drawing) {
		again = true;
		return drawing;
	}
	drawing = (async () => {
		do {
			again = false;
			await draw();
		} while (again && !left);
	})().finally(() => {
		drawing = null;
	});
	return drawing;
}

// Makes the tables again, the ERP's views when ERP rows are loaded, the item views from the fields found, and has
// Perspective ask DuckDB again.
async function draw() {
	const db = duck.value;
	if (!db || left) return;

	try {
		// What is on screen is drawn again first: the item fields take about a second more on a year.
		if (shown) {
			await db.freshRuns();
			await explore.value?.redraw();
			starters.value = await starterViews(db);
			return;
		}

		// The view left open can be an item view, so the first view waits for them.
		starters.value = await starterViews(db);
		if (!explore.value || left || shown) return;
		shown = true;
		const first = [...viewList.value, ...starters.value].find((view) => view.id === lastOpen);
		if (first) openView.value = first;
		await explore.value.show(first ?? starters.value[0]);
	} catch (error) {
		failure.value = error?.message || String(error);
	}
}

async function starterViews(db) {
	const [found] = await db.rows(ERP_ROWS);
	return [...fixedViews(), ...(found?.erp ? erpViews() : []), ...itemViews(await db.rows(ITEM_FIELDS))];
}

// Opens a view in Perspective: a starter view or a saved one. It shows the date range loaded.
async function chooseView(view) {
	shown = true;
	openView.value = view;
	await views.rememberOpen(view.id).catch(() => {});
	try {
		failure.value = "";
		await explore.value?.show(view);
	} catch (error) {
		failure.value = __("The view {0} could not be opened: {1}", [view.name, error?.message || error]);
	}
}

// Leaves the view open: what is on screen stays, but is no longer that view.
function leaveView() {
	openView.value = null;
	views.rememberOpen(null).catch(() => {});
}

function startSave() {
	saveError.value = "";
	saving.value = true;
}

async function saveView({ id, name }) {
	try {
		const saved = await views.save({ id, name, config: await explore.value.save() });
		viewList.value = await views.list();
		openView.value = saved;
		await views.rememberOpen(saved.id);
		saving.value = false;
	} catch (error) {
		saveError.value = error?.message || String(error);
	}
}

async function renameView(view, name) {
	if (!name) return;

	try {
		const saved = await views.save({ ...view, name });
		viewList.value = await views.list();
		if (openView.value?.id === saved.id) openView.value = saved;
	} catch (error) {
		failure.value = error?.message || String(error);
	}
}

async function removeView(view) {
	await views.remove(view.id);
	viewList.value = await views.list();
	if (openView.value?.id === view.id) leaveView();
}

function setRange(choice) {
	range.value = typeof choice === "string" ? presetRange(choice, host.now()) : { preset: null, from: choice.from, to: choice.to };
	rememberRange(host.storage, range.value);
	load();
}

// Opens a trace in the drawer, by its trace id (a click on its row in Perspective).
async function open(traceId) {
	opening = traceId;
	try {
		const { run, spans } = await duck.value.run(traceId);
		if (opening !== traceId || !run) return;

		selected.value = run;
		selectedSpans.value = spans;
	} catch (error) {
		if (opening === traceId) failure.value = error?.message || String(error);
	}
}

function close() {
	opening = null;
	selected.value = null;
	selectedSpans.value = [];
}

function closeOnEscape(event) {
	if (selected.value && event.key === "Escape" && !event.target?.closest?.("input, textarea, select, [contenteditable]")) close();
}

async function openCache() {
	try {
		const root = await host.opfs?.();
		return root ? await openDayCache(await opfsStore(root, host.site)) : null;
	} catch {
		// No private file system (a private window, say): every day is downloaded.
		return null;
	}
}
</script>
