<!-- License: MIT -->
<!-- The jobs of one tab. Today, Earlier, Later and No day planned are the caller's open jobs, read once in their groups
(`phone_visit.my_visits`). Done is every finished job, newest first, read a page at a time as the list is scrolled
(`phone_visit.done_visits`), in the shared virtual list (shared/virtual_list.js), which draws the cards on screen and asks for the
next page before the end. A contractor user has the same lists from `contractors/portal.py`: each card names its company when the
person works for more than one, and `company` narrows the list to one. A job with no customer (finished, cancelled or taken away)
shows its title. With `view` "map", an open-jobs tab shows its jobs on the shared map (shared/map.js), a pin at each job's Address,
and a tap on a pin opens the job. -->
<template>
	<div class="space-y-2">
		<div v-if="loading" class="space-y-2" aria-busy="true">
			<Skeleton v-for="n in 3" :key="n" class="h-24 w-full rounded-lg" />
		</div>
		<Alert v-else-if="failed" theme="red" :title="__('The jobs did not load.')" :primary-action="{ label: __('Try again'), onClick: reload }" />
		<p v-else-if="!jobs.length" class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6" data-empty>
			{{ isDone ? __("No finished jobs.") : __("No jobs.") }}
		</p>
		<template v-else-if="view === 'map' && !isDone">
			<MapPanel v-if="points.length" class="h-[60vh] overflow-hidden rounded-lg border border-outline-gray-2" :points="points" @pick="openJob" />
			<p v-else class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6" data-no-map>
				{{ __("No job here has a place on the map.") }}
			</p>
		</template>
		<VirtualList
			v-else-if="isDone"
			scroll="ancestor"
			:items="finished"
			:item-key="(job) => job.name"
			:row-height="CARD_HEIGHT"
			:gap="CARD_GAP"
			:has-more="hasMore"
			:busy="loadingMore"
			:failed="moreFailed"
			@more="loadMore"
		>
			<template #default="{ rows, totalSize, measure }">
				<ul class="relative" :style="{ height: totalSize + 'px' }" data-tab="done">
					<li
						v-for="row in rows"
						:key="row.key"
						:ref="measure"
						:data-index="row.index"
						class="absolute inset-x-0 top-0"
						:style="{ transform: `translateY(${row.start}px)` }"
					>
						<JobCard v-if="row.item" :job="row.item" :tab="tab" />
						<Skeleton v-else-if="!moreFailed" class="h-24 w-full rounded-lg" data-more />
					</li>
				</ul>
			</template>
		</VirtualList>
		<ul v-else class="space-y-2" :data-tab="tab">
			<li v-for="job in jobs" :key="job.name">
				<JobCard :job="job" :tab="tab" />
			</li>
		</ul>
		<Alert v-if="moreFailed" theme="red" :title="__('More jobs did not load.')" :primary-action="{ label: __('Try again'), onClick: loadMore }" />
	</div>
</template>

<script setup>
import { Alert, Skeleton } from "frappe-ui";
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { MapPanel } from "../../../shared/map.js";
import { newest } from "../../../shared/use_search.js";
import { VirtualList } from "../../../shared/virtual_list.js";
import { useReloads } from "../lib/context.js";
import { DONE } from "../lib/tabs.js";
import JobCard from "./JobCard.vue";

const props = defineProps({
	tab: { type: String, required: true },
	search: { type: String, default: "" },
	company: { type: String, default: "" },
	view: { type: String, default: "list" },
});
const router = useRouter();
const host = useHost();
const reloads = useReloads();

// A card is about this high until it is drawn and measured, and the cards are this far apart (Tailwind's space-y-2).
const CARD_HEIGHT = 128;
const CARD_GAP = 8;

const groups = ref([]);
const finished = ref([]);
const hasMore = ref(false);
const loading = ref(true);
const loadingMore = ref(false);
const failed = ref(false);
const moreFailed = ref(false);
let finishedFor = null;
// The reads of the lists: an answer for a search, a company or a tab the person has left is dropped.
const reads = newest();

const isDone = computed(() => props.tab === DONE);
const jobs = computed(() => (isDone.value ? finished.value : groups.value.find((group) => group.key === props.tab)?.visits ?? []));

// The jobs whose Address has a point, as the map takes them.
const points = computed(() =>
	jobs.value.filter((job) => job.lat != null && job.lng != null).map((job) => ({ id: job.name, lat: job.lat, lng: job.lng, label: job.label || job.subject })),
);
const openJob = (job) => router.push({ name: "job", params: { job } });

const search = () => props.search || undefined;
const company = () => props.company || undefined;

// What the finished list was read for: a new search or company reads it again.
const listKey = () => `${props.search}|${props.company}`;

async function reload() {
	const mine = reads.next();
	loading.value = true;
	failed.value = false;
	finishedFor = null;
	try {
		const answer = await host.call("my_visits", { search: search(), company: company() });
		if (!reads.isNewest(mine)) return;

		groups.value = answer.groups;
		await showTab(mine);
	} catch {
		if (reads.isNewest(mine)) failed.value = true;
	} finally {
		if (reads.isNewest(mine)) loading.value = false;
	}
}

// Finished jobs are read when their tab is first shown, and again after a new search.
async function showTab(mine) {
	if (!isDone.value || finishedFor === listKey()) return;

	const key = listKey();
	const page = await host.call("done_visits", { search: search(), company: company(), start: 0 });
	if (!reads.isNewest(mine)) return;

	finished.value = page.visits;
	hasMore.value = page.has_more;
	moreFailed.value = false;
	finishedFor = key;
}

async function loadMore() {
	if (loadingMore.value || !hasMore.value) return;
	const mine = reads.latest();
	loadingMore.value = true;
	moreFailed.value = false;
	try {
		const page = await host.call("done_visits", { search: search(), company: company(), start: finished.value.length });
		if (!reads.isNewest(mine)) return;

		finished.value = [...finished.value, ...page.visits];
		hasMore.value = page.has_more;
	} catch {
		if (reads.isNewest(mine)) moreFailed.value = true;
	} finally {
		loadingMore.value = false;
	}
}

async function changeTab() {
	if (loading.value) return;
	const mine = reads.next();
	failed.value = false;
	try {
		await showTab(mine);
	} catch {
		if (reads.isNewest(mine)) failed.value = true;
	}
}

watch(() => [props.search, props.company], reload);
watch(reloads, reload);
watch(() => props.tab, changeTab);

onMounted(reload);
</script>
