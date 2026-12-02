<!-- License: MIT -->
<!-- The Purchase Invoices page of a contractor user (`money.my_invoices`, `money.invoice_totals`), the portal row `/purchase-invoices`: three totals (not paid, overdue, paid in the last
30 days), the tabs Not paid, Paid and All, one search box (the invoice's number or its job), and one row for each invoice: its number
(a link to the invoice), the job, the invoice date, the due date, the amount, the status, when and by which check it was paid, and a PDF (the framework's print
view). Read only. The tab and the search are in the address. -->
<template>
	<div class="space-y-3">
		<h1 class="text-lg font-semibold text-ink-gray-9">{{ __("Purchase Invoices") }}</h1>
		<dl v-if="totals" class="grid grid-cols-1 gap-2 sm:grid-cols-3" data-totals>
			<div v-for="total in totalRows" :key="total.label" class="flex items-baseline justify-between gap-2 rounded-lg border border-outline-gray-2 bg-surface-base p-2 sm:block">
				<dt class="whitespace-nowrap text-xs text-ink-gray-6">{{ total.label }}</dt>
				<dd class="whitespace-nowrap text-base font-semibold text-ink-gray-9">{{ money(total.amount, totals.currency) }}</dd>
			</div>
		</dl>
		<TextInput v-model="typed" type="search" :placeholder="__('Search invoice or job')" :aria-label="__('Search invoices')">
			<template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
		</TextInput>
		<TabButtons fluid :model-value="tab" :options="tabs" @update:model-value="chooseTab" />
		<PagedRows
			method="my_invoices"
			field="invoices"
			:args="{ tab, search: search || undefined }"
			:empty-text="__('No invoices.')"
			:failed-text="__('The invoices did not load.')"
			:more-failed-text="__('More invoices did not load.')"
		>
			<template #row="{ item }">
				<div class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-invoice>
					<div class="flex items-start justify-between gap-2">
						<RouterLink :to="{ name: 'invoice', params: { name: item.name } }" class="text-base font-semibold text-ink-gray-9 hover:underline">{{ item.name }}</RouterLink>
						<span class="text-base font-semibold text-ink-gray-9">{{ money(item.amount, item.currency) }}</span>
					</div>
					<p class="text-sm text-ink-gray-7">{{ __("Job") }} {{ jobLabel(item.job) }}</p>
					<p class="text-sm text-ink-gray-6">{{ dayLabel(item.posting_date) }}<template v-if="item.due_date"> · {{ __("Due") }} {{ dayLabel(item.due_date) }}</template></p>
					<div class="flex items-center justify-between gap-2">
						<span class="flex items-center gap-2">
							<Badge :theme="statusTheme(item)" :label="__(item.status)" />
							<span v-if="item.status === 'Paid' && paidOn(item, dayLabel)" class="text-sm text-ink-gray-6" data-paid>{{ paidOn(item, dayLabel) }}</span>
						</span>
						<a :href="printUrl('Purchase Invoice', item.name)" target="_blank" rel="noopener" class="text-sm font-medium text-ink-blue-8 hover:underline">{{ __("PDF") }}</a>
					</div>
				</div>
			</template>
		</PagedRows>
	</div>
</template>

<script setup>
import { Badge, TabButtons, TextInput } from "frappe-ui";
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { useReloads } from "../../field_service/lib/context.js";
import { useListQuery } from "../lib/list_query.js";
import { jobLabel, money, moneyCall, paidOn, printUrl } from "../lib/money.js";
import { dayLabel } from "../../field_service/lib/visit.js";
import PagedRows from "./PagedRows.vue";

const host = useHost();
const reloads = useReloads();

const tabs = [
	{ value: "not_paid", label: __("Not paid") },
	{ value: "paid", label: __("Paid") },
	{ value: "all", label: __("All") },
];
const { tab, search, typed, chooseTab } = useListQuery(tabs, "not_paid");

const totals = ref(null);
const totalRows = computed(() => [
	{ label: __("Not paid"), amount: totals.value.not_paid },
	{ label: __("Overdue"), amount: totals.value.overdue },
	{ label: __("Paid, last 30 days"), amount: totals.value.paid_last_30_days },
]);

const STATUS_THEMES = { Paid: "green", Overdue: "red" };
const statusTheme = (invoice) => STATUS_THEMES[invoice.status] || "gray";

// The totals are a help, not the list: when they do not load, the list still shows.
async function readTotals() {
	try {
		totals.value = await moneyCall(host, "invoice_totals", {});
	} catch {
		totals.value = null;
	}
}

watch(reloads, readTotals);
onMounted(readTotals);
</script>
