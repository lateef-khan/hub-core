<!-- License: MIT -->
<!-- The Purchase Orders page of a contractor user (`money.my_orders`), the portal row `/purchase-orders`: the orders still to bill and the
billed ones, one search box (the order's number or its job), and one row for each order: its number (a link to the order), the job
(customer and unit), the visit day, the amount, how much is billed, and a PDF (the framework's print view). Read only. The tab and the search
are in the address. -->
<template>
	<div class="space-y-3">
		<h1 class="text-lg font-semibold text-ink-gray-9">{{ __("Purchase Orders") }}</h1>
		<TextInput v-model="typed" type="search" :placeholder="__('Search order or job')" :aria-label="__('Search orders')">
			<template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
		</TextInput>
		<TabButtons fluid :model-value="tab" :options="tabs" @update:model-value="chooseTab" />
		<PagedRows
			method="my_orders"
			field="orders"
			:args="{ tab, search: search || undefined }"
			:empty-text="tab === 'billed' ? __('No billed orders.') : __('No orders to bill.')"
			:failed-text="__('The orders did not load.')"
			:more-failed-text="__('More orders did not load.')"
		>
			<template #row="{ item }">
				<div class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-order>
					<div class="flex items-start justify-between gap-2">
						<RouterLink :to="{ name: 'order', params: { name: item.name } }" class="text-base font-semibold text-ink-gray-9 hover:underline">{{ item.name }}</RouterLink>
						<span class="text-base font-semibold text-ink-gray-9">{{ money(item.amount, item.currency) }}</span>
					</div>
					<p class="text-sm text-ink-gray-7">{{ __("Job") }} {{ jobLabel(item.job) }}</p>
					<p v-if="item.job?.visit_day" class="text-sm text-ink-gray-6">{{ __("Visit") }} {{ dayLabel(item.job.visit_day) }}</p>
					<div class="flex items-center justify-between gap-2">
						<span class="text-sm text-ink-gray-6">{{ Math.round(item.per_billed) }}% {{ __("billed") }}</span>
						<a :href="printUrl('Purchase Order', item.name)" target="_blank" rel="noopener" class="text-sm font-medium text-ink-blue-8 hover:underline">{{ __("PDF") }}</a>
					</div>
				</div>
			</template>
		</PagedRows>
	</div>
</template>

<script setup>
import { TabButtons, TextInput } from "frappe-ui";
import { RouterLink } from "vue-router";

import { __ } from "../../../shared/i18n.js";
import { useListQuery } from "../lib/list_query.js";
import { jobLabel, money, printUrl } from "../lib/money.js";
import { dayLabel } from "../../field_service/lib/visit.js";
import PagedRows from "./PagedRows.vue";

const tabs = [
	{ value: "to_bill", label: __("To bill") },
	{ value: "billed", label: __("Billed") },
];
const { tab, search, typed, chooseTab } = useListQuery(tabs, "to_bill");
</script>
