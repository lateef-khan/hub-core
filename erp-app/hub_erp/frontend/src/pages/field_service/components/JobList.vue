<!-- License: MIT -->
<!-- The jobs of one tab. Today, Earlier, Later and No day planned are the caller's open jobs, read once in their groups
(`phone_visit.my_visits`). Done is every finished job, newest first, read a page at a time as the list is scrolled
(`phone_visit.done_visits`). A contractor user has the same lists from `contractors/portal.py`: each card names its company when the
person works for more than one, and `company` narrows the list to one. A job with no customer (finished, cancelled or taken away)
shows its title. -->
<template>
	<div class="space-y-2">
		<div v-if="loading" class="space-y-2" aria-busy="true">
			<Skeleton v-for="n in 3" :key="n" class="h-24 w-full rounded-lg" />
		</div>
		<Alert v-else-if="failed" theme="red" :title="__('The jobs did not load.')" :primary-action="{ label: __('Try again'), onClick: reload }" />
		<p v-else-if="!jobs.length" class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6" data-empty>
			{{ isDone ? __("No finished jobs.") : __("No jobs.") }}
		</p>
		<ul v-else class="space-y-2" :data-tab="tab">
			<li v-for="job in jobs" :key="job.name">
				<RouterLink
					:to="{ name: 'job', params: { job: job.name } }"
					class="block rounded-lg border border-outline-gray-2 bg-surface-base p-3 hover:bg-surface-gray-1"
				>
					<div class="flex items-start justify-between gap-2">
						<span class="text-base font-semibold text-ink-gray-9">
							{{ timeWindow(job.exp_start_date, job.exp_end_date, { withDay: tab !== "today" }) || __("No time planned") }}
						</span>
						<Badge :theme="badgeTheme(job)" :label="__(isDone ? job.completion_status || job.status : job.status)" />
					</div>
					<p class="mt-1 text-sm font-medium text-ink-gray-8">{{ job.customer_name || job.subject }}</p>
					<p v-if="showCompany && job.company" class="text-sm text-ink-gray-6" data-company>{{ job.company }}</p>
					<p v-if="job.address" class="text-sm text-ink-gray-6">{{ job.address }}</p>
					<p v-if="job.serial_no" class="mt-1 text-sm text-ink-gray-6">{{ job.item_name || job.item_code }} · {{ job.serial_no }}</p>
					<p v-if="isDone && job.company" class="mt-1 text-xs text-ink-gray-5" data-finished>
						{{ job.name }}<template v-if="job.completed_on"> · {{ dayLabel(job.completed_on) }}</template>
					</p>
					<CoverageChips class="mt-2" :visit="job" />
				</RouterLink>
			</li>
		</ul>
		<div v-if="isDone && !loading && !failed && hasMore" ref="sentinel" class="py-2 text-center" data-more>
			<Button v-if="!observing" variant="subtle" :label="__('Load more')" :loading="loadingMore" @click="loadMore" />
			<Skeleton v-else-if="loadingMore" class="h-24 w-full rounded-lg" />
		</div>
		<Alert v-if="moreFailed" theme="red" :title="__('More jobs did not load.')" :primary-action="{ label: __('Try again'), onClick: loadMore }" />
	</div>
</template>

<script setup>
import { Alert, Badge, Button, Skeleton } from "frappe-ui";
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { useReloads } from "../lib/context.js";
import { DONE } from "../lib/tabs.js";
import { dayLabel, timeWindow } from "../lib/visit.js";
import CoverageChips from "./CoverageChips.vue";

const props = defineProps({
	tab: { type: String, required: true },
	search: { type: String, default: "" },
	company: { type: String, default: "" },
});
const host = useHost();
const reloads = useReloads();

const groups = ref([]);
const finished = ref([]);
const hasMore = ref(false);
const loading = ref(true);
const loadingMore = ref(false);
const failed = ref(false);
const moreFailed = ref(false);
const sentinel = ref(null);
const observing = ref(false);
let finishedFor = null;
let observer = null;

const isDone = computed(() => props.tab === DONE);
const jobs = computed(() => (isDone.value ? finished.value : groups.value.find((group) => group.key === props.tab)?.visits ?? []));

const showCompany = computed(() => (host.boot?.companies?.length ?? 0) > 1);
const doneTheme = (job) => (job.status === "Cancelled" ? "red" : job.completion_status === "Fully Completed" ? "green" : "amber");
const badgeTheme = (job) => (isDone.value ? doneTheme(job) : job.status === "Working" ? "blue" : "gray");
const search = () => props.search || undefined;
const company = () => props.company || undefined;

// What the finished list was read for: a new search or company reads it again.
const listKey = () => `${props.search}|${props.company}`;

async function reload() {
	loading.value = true;
	failed.value = false;
	finishedFor = null;
	try {
		groups.value = (await host.call("my_visits", { search: search(), company: company() })).groups;
		await showTab();
	} catch {
		failed.value = true;
	} finally {
		loading.value = false;
	}
}

// Finished jobs are read when their tab is first shown, and again after a new search.
async function showTab() {
	if (!isDone.value || finishedFor === listKey()) return;
	const page = await host.call("done_visits", { search: search(), company: company(), start: 0 });
	finished.value = page.visits;
	hasMore.value = page.has_more;
	finishedFor = listKey();
}

async function loadMore() {
	if (loadingMore.value || !hasMore.value) return;
	loadingMore.value = true;
	moreFailed.value = false;
	try {
		const page = await host.call("done_visits", { search: search(), company: company(), start: finished.value.length });
		finished.value = [...finished.value, ...page.visits];
		hasMore.value = page.has_more;
	} catch {
		moreFailed.value = true;
		return;
	} finally {
		loadingMore.value = false;
	}
	// The end of a short list can still be in view: watch it again, which asks once more.
	await nextTick();
	watchEnd();
}

async function changeTab() {
	if (loading.value) return;
	failed.value = false;
	try {
		await showTab();
	} catch {
		failed.value = true;
	}
}

// The list loads the next page when its end comes into view.
function watchEnd() {
	observer?.disconnect();
	if (typeof IntersectionObserver !== "function" || !sentinel.value) return;
	observing.value = true;
	observer = new IntersectionObserver((entries) => entries.some((entry) => entry.isIntersecting) && loadMore());
	observer.observe(sentinel.value);
}

watch(() => [props.search, props.company], reload);
watch(reloads, reload);
watch(() => props.tab, changeTab);
watch(sentinel, () => nextTick(watchEnd));

onMounted(reload);
onBeforeUnmount(() => observer?.disconnect());
</script>
