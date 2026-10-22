<!-- License: MIT -->
<!-- "Right now": the counts of the open cases, the visits booked, the draft RMAs and the open orders, and a list of those orders. -->
<template>
	<section class="flex flex-col gap-3 rounded-xl border border-outline-gray-2 bg-surface-white p-4">
		<h2 class="text-base font-medium text-ink-gray-9">{{ __("Right now") }}</h2>
		<div v-for="row in rows" :key="row.key" class="flex items-center justify-between gap-2" :data-row="row.key">
			<span>{{ row.label }}</span>
			<Badge size="lg" :theme="row.count ? 'blue' : 'gray'" :label="row.count" />
		</div>
		<template v-if="data.orders.length">
			<h3 class="mt-2 text-sm font-medium text-ink-gray-6">{{ __("Orders") }}</h3>
			<div v-for="order in data.orders" :key="order.name" class="flex items-center justify-between gap-2 text-sm">
				<a :href="host.formLink('Sales Order', order.name)">{{ order.name }}</a>
				<span class="text-ink-gray-5">{{ __(order.status) }}</span>
			</div>
		</template>
	</section>
</template>

<script setup>
import { Badge } from "frappe-ui";
import { computed } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { nowRows } from "../lib/chips.js";

const props = defineProps({ data: { type: Object, required: true } });
const host = useHost();
const rows = computed(() => nowRows(props.data.now, __));
</script>
