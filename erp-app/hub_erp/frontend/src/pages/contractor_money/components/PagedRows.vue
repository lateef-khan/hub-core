<!-- License: MIT -->
<!-- The rows of a money list (Purchase Orders, Invoices): one call of money.py (`method`) a page at a time, in the shared virtual list
(shared/virtual_list.js), which draws the rows on screen and asks for the next page before the end. The caller draws a row (the `row`
slot). The first page is read again when `args` change (the tab or the search) and when the person taps Retry on the no-connection
bar. `field` is the name of the rows in the answer. -->
<template>
	<div class="space-y-2">
		<div v-if="loading" class="space-y-2" aria-busy="true">
			<Skeleton v-for="n in 3" :key="n" class="h-24 w-full rounded-lg" />
		</div>
		<Alert v-else-if="failed" theme="red" :title="failedText" :primary-action="{ label: __('Try again'), onClick: reload }" />
		<p v-else-if="!items.length" class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6" data-empty>
			{{ emptyText }}
		</p>
		<VirtualList
			v-else
			scroll="ancestor"
			:items="items"
			:item-key="(item) => item.name"
			:row-height="ROW_HEIGHT"
			:gap="ROW_GAP"
			:has-more="hasMore"
			:busy="loadingMore"
			:failed="moreFailed"
			@more="loadMore"
		>
			<template #default="{ rows, totalSize, measure }">
				<ul class="relative" :style="{ height: totalSize + 'px' }">
					<li
						v-for="row in rows"
						:key="row.key"
						:ref="measure"
						:data-index="row.index"
						class="absolute inset-x-0 top-0"
						:style="{ transform: `translateY(${row.start}px)` }"
					>
						<slot v-if="row.item" name="row" :item="row.item" />
						<Skeleton v-else-if="!moreFailed" class="h-24 w-full rounded-lg" data-more />
					</li>
				</ul>
			</template>
		</VirtualList>
		<Alert v-if="moreFailed" theme="red" :title="moreFailedText" :primary-action="{ label: __('Try again'), onClick: loadMore }" />
	</div>
</template>

<script setup>
import { Alert, Skeleton } from "frappe-ui";
import { onMounted, ref, watch } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { newest } from "../../../shared/use_search.js";
import { VirtualList } from "../../../shared/virtual_list.js";
import { useReloads } from "../../field_service/lib/context.js";
import { moneyCall } from "../lib/money.js";

const props = defineProps({
	method: { type: String, required: true },
	field: { type: String, required: true },
	// The call's arguments but `start`: the tab and the search.
	args: { type: Object, required: true },
	emptyText: { type: String, required: true },
	failedText: { type: String, required: true },
	moreFailedText: { type: String, required: true },
});
const host = useHost();
const reloads = useReloads();

// A row is about this high until it is drawn and measured, and the rows are this far apart (Tailwind's space-y-2).
const ROW_HEIGHT = 104;
const ROW_GAP = 8;

const items = ref([]);
const hasMore = ref(false);
const loading = ref(true);
const loadingMore = ref(false);
const failed = ref(false);
const moreFailed = ref(false);
// The first-page reads: an answer for a tab or search the person has left is dropped.
const reads = newest();

const page = (start) => moneyCall(host, props.method, { ...props.args, start });

async function reload() {
	const mine = reads.next();
	loading.value = true;
	failed.value = false;
	moreFailed.value = false;
	loadingMore.value = false;
	try {
		const answer = await page(0);
		if (!reads.isNewest(mine)) return;
		items.value = answer[props.field];
		hasMore.value = answer.has_more;
	} catch {
		if (reads.isNewest(mine)) failed.value = true;
	} finally {
		if (reads.isNewest(mine)) loading.value = false;
	}
}

async function loadMore() {
	if (loadingMore.value || !hasMore.value) return;
	const mine = reads.latest();
	loadingMore.value = true;
	moreFailed.value = false;
	try {
		const answer = await page(items.value.length);
		if (!reads.isNewest(mine)) return;
		items.value = [...items.value, ...answer[props.field]];
		hasMore.value = answer.has_more;
	} catch {
		if (reads.isNewest(mine)) moreFailed.value = true;
	} finally {
		if (reads.isNewest(mine)) loadingMore.value = false;
	}
}

watch(() => JSON.stringify(props.args), reload);
watch(reloads, reload);

onMounted(reload);
</script>
