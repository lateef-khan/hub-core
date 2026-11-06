<!-- License: MIT -->
<!-- "History": what happened to the customer's units and cases, by day, newest first. The events come a page at a time
(`history_page`) as the card is scrolled, in the shared virtual list (shared/virtual_list.js). The first page is asked for
when the card is drawn, so the rest of the summary does not wait for it. -->
<template>
	<section class="flex min-w-0 flex-col gap-3 rounded-xl border border-outline-gray-2 bg-surface-base p-4">
		<h2 class="text-base font-medium text-ink-gray-9">{{ __("History") }}</h2>
		<div v-if="loading" class="flex flex-col gap-2" aria-busy="true">
			<Skeleton v-for="n in 3" :key="n" class="h-10 w-full rounded-lg" />
		</div>
		<Alert
			v-else-if="failedFirst"
			theme="red"
			:title="__('The history did not load.')"
			:primary-action="{ label: __('Try again'), onClick: read }"
		/>
		<p v-else-if="!events.length" class="text-sm text-ink-gray-5">{{ __("Nothing has happened yet.") }}</p>
		<VirtualList
			v-else
			scroll="self"
			class="max-h-96 overflow-y-auto"
			data-list="history"
			:items="lines"
			:item-key="(line) => line.key"
			:row-height="ROW_HEIGHT"
			:has-more="paged.hasMore.value"
			:busy="paged.busy.value"
			:failed="paged.failed.value"
			@more="paged.more"
		>
			<template #default="{ rows, totalSize, measure }">
				<div class="relative" :style="{ height: totalSize + 'px' }">
					<div
						v-for="row in rows"
						:key="row.key"
						:ref="measure"
						:data-index="row.index"
						class="absolute inset-x-0 top-0"
						:style="{ transform: `translateY(${row.start}px)` }"
					>
						<h3 v-if="row.item?.day" class="pb-1 pt-2 text-sm text-ink-gray-5" :data-day="row.item.day">{{ row.item.label }}</h3>
						<div v-else-if="row.item" class="py-1" data-event>
							<div class="break-words">
								<a v-if="row.item.event.doctype && row.item.event.name" :href="host.formLink(row.item.event.doctype, row.item.event.name)">{{ row.item.event.kind }}</a>
								<span v-else>{{ row.item.event.kind }}</span>
								<span v-if="row.item.event.status" class="text-ink-gray-5"> · {{ __(row.item.event.status) }}</span>
							</div>
							<div v-if="row.item.event.detail || row.item.event.serial_no" class="break-words text-sm text-ink-gray-5">
								{{ [row.item.event.serial_no, row.item.event.detail].filter(Boolean).join(" · ") }}
							</div>
						</div>
						<Skeleton v-else-if="!paged.failed.value" class="h-10 w-full rounded-lg" data-more />
					</div>
				</div>
			</template>
		</VirtualList>
		<Alert
			v-if="paged.failed.value"
			theme="red"
			:title="__('More history did not load.')"
			:primary-action="{ label: __('Try again'), onClick: paged.more }"
		/>
	</section>
</template>

<script setup>
import { Alert, Skeleton } from "frappe-ui";
import { computed, onMounted, ref } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { VirtualList } from "../../../shared/virtual_list.js";
import { usePagedList } from "../lib/paged_list.js";
import { eventKey, timelineRows } from "../lib/timeline.js";

const props = defineProps({ data: { type: Object, required: true } });
const host = useHost();

// A heading is about this high, an event with its second line a bit more; the list measures each once it is drawn.
const ROW_HEIGHT = 48;

const loading = ref(true);
const failedFirst = ref(false);
const customer = () => props.data.customer.name;
const paged = usePagedList((start) => host.call("history_page", { customer: customer(), start }), eventKey);
const events = paged.rows;
const lines = computed(() => timelineRows(events.value, host.today, __, host.formatDate));

async function read() {
	loading.value = true;
	failedFirst.value = false;
	try {
		paged.first(await host.call("history_page", { customer: customer(), start: 0 }));
	} catch {
		failedFirst.value = true;
	} finally {
		loading.value = false;
	}
}

onMounted(read);
</script>
