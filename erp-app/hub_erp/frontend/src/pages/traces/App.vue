<!-- License: MIT -->
<!-- The Traces page (docs/erp-app/traces-page.md): the job runs and API calls of a date range, from the site's day files
and the ones not shipped yet, as one set. The filters are a bar on top, the kind first; then five numbers, a chart of runs and
calls a day (a week past 92 days) and the table. A run or a call opens in a drawer at the side. A wide range shows what is
loaded and keeps loading. -->
<template>
	<!-- The page keeps the drawer's room free only when it is wide enough to keep a usable width beside it (it is not when the
	Ask AI panel is open beside it); when it is narrower, the drawer covers its right side. -->
	<div class="[container-type:inline-size]">
		<div class="space-y-4 pb-8 pt-4" :class="selected ? '[@container(min-width:60rem)]:pr-[28rem]' : ''">
			<div class="flex flex-wrap items-center gap-2">
				<span class="flex-1" />
				<Badge v-if="openView" theme="blue" size="lg" data-open-view>
					{{ __("View: {0}", [openView.name]) }}
					<button type="button" class="ml-1" :aria-label="__('Leave the view')" @click="leaveView">✕</button>
				</Badge>
				<ViewsMenu :views="viewList" :can-save="Boolean(itemOperation && picked)" @open="openSaved" @rename="renameView" @remove="removeView" @new="startSave(true)" />
				<Badge v-if="cacheBytes !== null" theme="gray" :label="__('Cache {0} of {1}', [megabytes(cacheBytes), megabytes(CACHE_CAP)])" />
				<Button icon-left="lucide-refresh-cw" :label="__('Refresh')" :loading="loading" @click="load" />
			</div>

			<FilterBar :range="range" :filters="filters" :options="options" :today="today" @range="setRange" @update:filters="setFilters" />

			<Alert v-if="failure" theme="red" :title="failure" />
			<Alert v-if="noBucket" theme="amber" :title="__('This site has no bucket, so only the runs and calls of the last 2 days, not shipped yet, are here.')" />
			<Alert
				v-if="failedDays.length"
				theme="red"
				:title="__('{0} day files could not be downloaded, so their runs and calls are missing.', [failedDays.length])"
				:primary-action="{ label: __('Try again'), onClick: load }"
			/>
			<Alert
				v-if="stopped"
				theme="amber"
				:title="__('Loading stopped: {0} of {1} days are loaded.', [progress.days, progress.totalDays])"
				:primary-action="{ label: __('Load again'), onClick: load }"
			/>
			<Alert v-if="truncated" theme="amber" :title="__('Cut at 20 MB: only the oldest runs and calls not shipped yet came. The newest are missing until tonight\'s ship.')" />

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

			<div class="grid grid-cols-2 gap-3 md:grid-cols-5" data-totals>
				<div v-for="card in cards" :key="card.label" class="rounded-lg border border-outline-gray-2 p-3">
					<p class="text-sm text-ink-gray-5">{{ card.label }}</p>
					<p class="mt-1 text-2xl font-semibold tabular-nums" :class="card.red ? 'text-ink-red-4' : 'text-ink-gray-9'">{{ card.value }}</p>
					<p class="mt-0.5 text-sm tabular-nums text-ink-gray-5">{{ card.note }}</p>
				</div>
			</div>

			<div ref="runsChart" class="h-80 rounded-lg border border-outline-gray-2 p-3">
				<BarChart
					:title="grain === 'week' ? __('Runs and calls per week') : __('Runs and calls per day')"
					:subtitle="partial ? __('So far: the range is still loading') : undefined"
					:data="periods"
					x="period"
					:y="chartSeries"
					:stacked="metric === 'runs'"
					:series-config="seriesConfig"
					:loading="!periods.length && loading"
				>
					<template #actions>
						<TabButtons v-model="metric" :options="metrics" />
					</template>
				</BarChart>
			</div>

			<ItemsCard
				v-if="options.itemOperations.length"
				ref="itemsCard"
				:grain="grain"
				:operation="itemOperation"
				:operations="options.itemOperations"
				:fields="itemFields"
				:picked="picked"
				:counted="itemCounts"
				:values="viewValues"
				:item-match="filters.itemMatch"
				:days="partial ? progress.days : dayCount(range.from, range.to)"
				:busy="itemsBusy"
				@pick-operation="(operation) => setFilters({ ...filters, operations: [operation] })"
				@pick-field="pickField"
				@filter="keepRunsWith"
				@save="startSave(false)"
			/>

			<div v-if="filters.itemMatch" class="flex items-center gap-2 text-sm" data-item-match>
				<Badge theme="blue" size="lg">
					{{ __("Only runs with an item: {0}", [filters.itemMatch.label]) }}
					<button type="button" class="ml-1" :aria-label="__('Show every run')" @click="keepRunsWith(null)">✕</button>
				</Badge>
			</div>

			<RunTable
				v-model:sort="sort"
				:rows="rows"
				:total="totals?.runs ?? 0"
				:has-more="rows.length < (totals?.runs ?? 0)"
				:busy="rowsBusy"
				:selected="selected?.trace_id ?? null"
				@more="moreRows"
				@select="open"
			/>

			<RunDrawer v-if="selected" :run="selected" :spans="selectedSpans" @close="close" @error-log="(traceId) => host.openErrorLog(traceId)" />

			<SaveView
				v-if="saving"
				:operation="itemOperation"
				:item="picked.item"
				:field="picked.field"
				:series="saving.series"
				:current="saving.asNew ? null : openView"
				:views="viewList"
				:error="saveError"
				@save="saveView"
				@close="saving = null"
			/>
		</div>
	</div>
</template>

<script setup>
import { BarChart, useChartTokens } from "frappe-ui/charts";
import { Alert, Badge, Button, TabButtons } from "frappe-ui";
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import FilterBar from "./components/FilterBar.vue";
import ItemsCard from "./components/ItemsCard.vue";
import RunDrawer from "./components/RunDrawer.vue";
import RunTable from "./components/RunTable.vue";
import SaveView from "./components/SaveView.vue";
import ViewsMenu from "./components/ViewsMenu.vue";
import { CACHE_CAP, openDayCache, opfsStore } from "./lib/day_cache.js";
import { CHUNK_DAYS, dayCount } from "./lib/day_links.js";
import { download } from "./lib/download.js";
import { CALL, JOB, startDuck } from "./lib/duck.js";
import { count, duration, megabytes } from "./lib/format.js";
import { loadRange } from "./lib/load.js";
import { firstRange, presetRange, rememberRange, utcDay } from "./lib/range.js";
import { OTHER, RESULT } from "./lib/breakdown.js";
import { chartColors } from "./lib/theme_colors.js";
import { browserViews } from "./lib/views.js";

defineProps({ route: { type: Array, default: () => [] } });

const host = useHost();
const PAGE = 100;
const NO_FILTERS = { kind: "all", operations: [], result: "all", errorTypes: [], startedBy: "all", services: [], itemMatch: null };

const today = utcDay(host.now());
const range = ref(firstRange(host.storage, host.now()));
const filters = ref({ ...NO_FILTERS });
const options = ref({ operations: [], errorTypes: [], services: [], itemOperations: [] });
const sort = ref({ id: "started", desc: true });
const metric = ref("runs");

const loading = ref(false);
const failure = ref("");
const noBucket = ref(false);
const truncated = ref(false);
const failedDays = ref([]);
const progress = ref(null);
const cacheBytes = ref(null);

const totals = ref(null);
const periods = ref([]);
const rows = ref([]);
const rowsBusy = ref(false);
const selected = ref(null);
const selectedSpans = ref([]);

// The Items card: the field picked (`{ item, field }`), what the operation's items carry, and the counts by the field's values.
const views = browserViews(host.storage, host.site, host.user);
const viewList = ref([]);
const openView = ref(null);
const picked = ref(null);
const itemFields = ref(null);
const itemCounts = ref(null);
const itemsBusy = ref(false);
// The save dialog, while it is open: `{ series, asNew }`.
const saving = ref(null);
const saveError = ref("");
const itemsCard = ref(null);

const duck = shallowRef(null);
let cache = null;
let running = null;
// Set once the page is taken down: an engine that finishes starting after that is stopped at once.
let left = false;
// The "not permitted" screen is shown once, though both calls are refused.
let refused = false;
// Each query round has a number; an answer of an older round is dropped.
let round = 0;
let itemsRound = 0;

const grain = computed(() => (dayCount(range.value.from, range.value.to) > CHUNK_DAYS ? "week" : "day"));
const partial = computed(() => Boolean(progress.value && !progress.value.done));
const stopped = computed(() => partial.value && !loading.value);
const query = computed(() => ({ ...filters.value, range: { from: range.value.from, to: range.value.to } }));
// The labels and colors of the view open, while the card shows its own operation and field.
const viewValues = computed(() => {
	const view = openView.value;
	const same = view && picked.value && view.operation === itemOperation.value && view.field === picked.value.field && view.item === picked.value.item;
	return same ? view.values : [];
});
// The one operation of the Operation filter, when it has items in the range: the operation the Items card shows.
const itemOperation = computed(() => {
	const [operation, ...more] = filters.value.operations;
	return operation && !more.length && options.value.itemOperations.includes(operation) ? operation : null;
});

const metrics = [
	{ value: "runs", label: __("Runs and calls") },
	{ value: "failures", label: __("Failures") },
	{ value: "p95", label: __("Duration p95") },
];
const chartSeries = computed(() => ({ runs: ["jobs", "calls", "failed"], failures: ["failed"], p95: ["duration_p95"] })[metric.value]);
const runsChart = ref();
const { tokens } = useChartTokens(runsChart);
// The chart's own tokens are read again when the Desk flips light and dark: read the theme's colors with them.
const themeColors = computed(() => ({ tokens: tokens.value, colors: chartColors(runsChart.value) }));
const seriesConfig = computed(() => {
	const { colors } = themeColors.value;

	return {
		jobs: { label: __("Job runs"), color: colors.ok },
		calls: { label: __("API calls"), color: colors.calls },
		failed: { label: __("Failed"), color: colors.failed },
		duration_p95: { label: __("Duration p95 (s)") },
	};
});

// The five cards. With both kinds, the counts say how many are job runs and how many API calls. A call a 4xx refused is not
// a failure (OpenTelemetry's rule for a server span): with only calls, the Refused card counts them.
const cards = computed(() => {
	const t = totals.value ?? {};
	const kind = filters.value.kind;
	const days = partial.value ? progress.value.days : dayCount(range.value.from, range.value.to);
	const soFar = partial.value ? ` ${__("so far")}` : "";
	const share = (part) => ((100 * part) / t.runs).toFixed(2);

	const totalNote = () => {
		if (kind === "all" && t.runs) return __("{0} job runs · {1} API calls", [count(t.job_runs), count(t.calls)]);
		if (t.runs && days) return __("{0} a day", [perDay(t.runs / days)]);
		return "";
	};
	const failedNote = () => {
		if (!t.runs) return "";
		if (kind === "all") return __("{0}% · {1} runs, {2} calls", [share(t.failed), count(t.failed_runs), count(t.failed_calls)]);
		return __("{0}%", [share(t.failed)]);
	};
	const operationsNote = () => {
		if (kind === "all" && t.operations) return __("{0} jobs · {1} API methods", [count(t.job_operations), count(t.call_operations)]);
		if (t.failing_operations) return __("{0} had a failure", [t.failing_operations]);
		return "";
	};

	const total = {
		label: { [JOB]: __("Runs"), [CALL]: __("API calls") }[kind] ?? __("Runs and calls"),
		value: count(t.runs),
		note: totalNote(),
	};
	const failed = {
		label: { [JOB]: __("Failed runs"), [CALL]: __("Failed (5xx)") }[kind] ?? __("Failed"),
		value: count(t.failed),
		red: t.failed > 0,
		note: failedNote(),
	};
	const operations = {
		label: __("Operations"),
		value: count(t.operations),
		note: operationsNote(),
	};
	const slowest = { label: __("Duration p95"), value: duration(t.duration_p95), note: t.runs ? __("slowest {0}", [duration(t.duration_max)]) : "" };
	const last =
		kind === CALL
			? { label: __("Refused (4xx)") + soFar, value: count(t.refused), note: t.runs ? __("{0}% · not failures", [share(t.refused)]) : "" }
			: {
					label: kind === JOB ? __("Wait in queue p95") : __("Wait in queue p95 · jobs"),
					value: duration(t.wait_p95),
					note: t.job_runs ? __("longest {0}", [duration(t.wait_max)]) : "",
				};

	return [
		{ ...total, label: total.label + soFar },
		{ ...failed, label: failed.label + soFar },
		operations,
		slowest,
		last,
	];
});

onMounted(async () => {
	window.addEventListener("keydown", step);
	try {
		cache = await openCache();
		const started = await (host.startDuck ?? startDuck)(host.assets);
		if (left) {
			started.close();
			return;
		}
		duck.value = started;
		viewList.value = await views.list();
		const last = await views.lastOpen();
		const view = last && viewList.value.find((saved) => saved.id === last);
		if (view) openSaved(view);
	} catch (error) {
		failure.value = __("The page could not start its query engine in this browser: {0}", [error?.message || error]);
		return;
	}
	await load();
});

onBeforeUnmount(() => {
	left = true;
	window.removeEventListener("keydown", step);
	running?.abort();
	duck.value?.close();
});

watch([filters, sort], () => refresh({ options: false }), { deep: true });
watch(picked, () => refreshItems());

// Loads the range again, from the start: the day files (most from the browser's cache) and the runs not shipped yet.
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
				return refresh({ options: true });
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
		if (running === stopper && !left) {
			loading.value = false;
			if (progress.value && !stopper.signal.aborted) progress.value = { ...progress.value, done: true };
			cacheBytes.value = cache ? await cache.usage() : null;
			await refresh({ options: true });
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

// Asks DuckDB again for what is on screen.
async function refresh({ options: withOptions }) {
	if (!duck.value || left) return;

	const mine = (round += 1);
	const db = duck.value;
	try {
		const [newTotals, newPeriods, firstRows, newOptions] = await Promise.all([
			db.totals(query.value),
			db.perPeriod(query.value, grain.value),
			db.runs(query.value, { sort: sort.value, limit: PAGE }),
			withOptions ? db.options(query.value.range) : null,
		]);
		if (mine !== round) return;

		totals.value = newTotals;
		periods.value = newPeriods;
		rows.value = firstRows;
		if (newOptions) options.value = newOptions;
	} catch (error) {
		if (mine === round) failure.value = error?.message || String(error);
	}
	await refreshItems();
}

// Asks DuckDB again for the Items card: the fields of the operation's items, and the counts by the picked field. The card counts the
// items of the runs the filters keep, but not the legend's own filter, so every value stays on it to click.
async function refreshItems() {
	if (!duck.value || left) return;

	const mine = (itemsRound += 1);
	const operation = itemOperation.value;
	if (!operation) {
		itemFields.value = null;
		itemCounts.value = null;
		return;
	}

	const db = duck.value;
	const filtersOfCard = { ...query.value, itemMatch: null };
	itemsBusy.value = true;
	try {
		const fields = await db.itemFields(filtersOfCard, operation);
		if (mine !== itemsRound) return;

		const field = picked.value ?? { item: null, field: RESULT };
		const counted = await db.itemsPerPeriod(filtersOfCard, grain.value, { operation, ...field });
		if (mine !== itemsRound) return;

		itemFields.value = fields;
		itemCounts.value = counted;
		if (!picked.value) picked.value = field;

		const match = filters.value.itemMatch;
		const sameOther =
			match?.bucket === OTHER && match.operation === operation && match.item === field.item && match.field === field.field;
		if (sameOther && JSON.stringify(match.top) !== JSON.stringify(counted.top)) {
			filters.value = { ...filters.value, itemMatch: { ...match, top: counted.top } };
		}
	} catch (error) {
		if (mine === itemsRound) failure.value = error?.message || String(error);
	} finally {
		if (mine === itemsRound) itemsBusy.value = false;
	}
}

function pickField(field) {
	picked.value = field;
	if (filters.value.itemMatch) filters.value = { ...filters.value, itemMatch: null };
}

// A click on a value of the Items card's legend: the run table keeps the runs with such an item. `entry` null shows every run.
function keepRunsWith(entry) {
	const itemMatch = entry && {
		operation: itemOperation.value,
		item: picked.value.item,
		field: picked.value.field,
		bucket: entry.value,
		top: itemCounts.value?.top ?? [],
		label: entry.label,
	};
	filters.value = { ...filters.value, itemMatch };
}

// Opens a saved view: the Operation filter holds its operation, and the card its field and labels. The range and other filters stay.
function openSaved(view) {
	openView.value = view;
	picked.value = { item: view.item, field: view.field };
	views.rememberOpen(view.id);
	filters.value = { ...filters.value, operations: [view.operation], itemMatch: null };
}

function leaveView() {
	openView.value = null;
	views.rememberOpen(null);
}

function startSave(asNew) {
	if (!itemOperation.value || !picked.value) return;

	saveError.value = "";
	saving.value = { series: itemsCard.value?.series ?? [], asNew };
}

async function saveView({ id, name, values }) {
	try {
		const saved = await views.save({ id, name, operation: itemOperation.value, item: picked.value.item, field: picked.value.field, values });
		viewList.value = await views.list();
		openView.value = saved;
		await views.rememberOpen(saved.id);
		saving.value = null;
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

async function moreRows() {
	if (rowsBusy.value || !duck.value) return;

	rowsBusy.value = true;
	const mine = round;
	try {
		const next = await duck.value.runs(query.value, { sort: sort.value, offset: rows.value.length, limit: PAGE });
		if (mine === round) rows.value = [...rows.value, ...next];
	} finally {
		rowsBusy.value = false;
	}
}

function setRange(choice) {
	range.value = typeof choice === "string" ? presetRange(choice, host.now()) : { preset: null, from: choice.from, to: choice.to };
	rememberRange(host.storage, range.value);
	load();
}

function setFilters(next) {
	const operationChanged = next.operations.join() !== filters.value.operations.join();
	filters.value = operationChanged ? { ...next, itemMatch: null } : next;
	if (!operationChanged) return;

	// Another operation: the card starts again on the item's result, and a view of another operation is left.
	picked.value = null;
	if (openView.value && next.operations.join() !== openView.value.operation) leaveView();
}

async function open(run) {
	selected.value = run;
	selectedSpans.value = [];
	const spans = await duck.value.run(run.trace_id);
	if (selected.value?.trace_id === run.trace_id) selectedSpans.value = spans;
}

function close() {
	selected.value = null;
	selectedSpans.value = [];
}

// The up and down arrow keys step through the runs while the drawer is open; Escape closes it.
function step(event) {
	if (!selected.value || event.target?.closest?.("input, textarea, select, [contenteditable]")) return;

	if (event.key === "Escape") {
		close();
		return;
	}

	const by = { ArrowDown: 1, ArrowUp: -1 }[event.key];
	if (!by) return;

	event.preventDefault();
	const at = rows.value.findIndex((row) => row.trace_id === selected.value.trace_id);
	const next = rows.value[at + by];
	if (next) open(next);
}

function perDay(value) {
	return value < 10 ? value.toFixed(1) : count(Math.round(value));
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
