<!-- License: MIT -->
<!-- One Purchase Order of a contractor user (`money.get_order`): its number, status, amount, date and share billed; the job card (the job,
its customer and unit); the Purchase Invoices that bill it; the lines; and Download PDF (Frappe's print view). Read only. An order the
person may not read, and one that is not there, say the same: this purchase order is not available. -->
<template>
	<div class="space-y-3">
		<Button variant="ghost" size="sm" icon-left="lucide-chevron-left" :label="__('Purchase Orders')" :route="{ name: 'orders' }" />
		<Skeleton v-if="loading" class="h-40 w-full rounded-lg" />
		<Alert v-else-if="missing" theme="red" :title="__('This purchase order is not available.')" data-missing />
		<Alert v-else-if="failed" theme="red" :title="__('This purchase order did not load.')" :primary-action="{ label: __('Try again'), onClick: load }" />
		<template v-else>
			<section class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-head>
				<div class="flex items-start justify-between gap-2">
					<h1 class="text-lg font-semibold text-ink-gray-9">{{ order.name }}</h1>
					<Badge theme="gray" :label="__(order.status)" />
				</div>
				<p class="text-xl font-semibold text-ink-gray-9">{{ money(order.amount, order.currency) }}</p>
				<p class="text-sm text-ink-gray-6">{{ dayLabel(order.transaction_date) }} · {{ Math.round(order.per_billed) }}% {{ __("billed") }}</p>
			</section>

			<section v-if="order.job" class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-job>
				<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-6">{{ __("Job") }}</h2>
				<a :href="`/field-service/${encodeURIComponent(order.job.task)}`" class="text-base font-medium text-ink-gray-9 hover:underline">{{ order.job.task }}</a>
				<p v-if="order.job.customer_name" class="text-sm text-ink-gray-7">{{ order.job.customer_name }}</p>
				<p v-if="order.job.unit" class="text-sm text-ink-gray-7">{{ order.job.unit }}</p>
			</section>

			<section v-if="order.invoices.length" class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-invoices>
				<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-6">{{ __("Purchase Invoices") }}</h2>
				<RouterLink
					v-for="invoice in order.invoices"
					:key="invoice"
					:to="{ name: 'invoice', params: { name: invoice } }"
					class="block text-base font-medium text-ink-gray-9 hover:underline"
				>{{ invoice }}</RouterLink>
			</section>

			<section class="rounded-lg border border-outline-gray-2 bg-surface-base p-3">
				<h2 class="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-gray-6">{{ __("Lines") }}</h2>
				<ul class="divide-y divide-outline-gray-1">
					<li v-for="(line, index) in order.lines" :key="index" class="flex items-start justify-between gap-2 py-1.5 text-sm" data-line>
						<span class="min-w-0 flex-1 text-ink-gray-9">{{ line.item_name }}</span>
						<span class="text-ink-gray-6">{{ line.qty }} × {{ money(line.rate, order.currency) }}</span>
						<span class="w-20 text-end font-medium text-ink-gray-9">{{ money(line.amount, order.currency) }}</span>
					</li>
				</ul>
			</section>

			<a :href="printUrl('Purchase Order', order.name)" target="_blank" rel="noopener" class="block rounded-md border border-outline-gray-2 bg-surface-base px-3 py-2 text-center text-sm font-medium text-ink-gray-8 hover:bg-surface-gray-1">{{ __("Download PDF") }}</a>
		</template>
	</div>
</template>

<script setup>
import { Alert, Badge, Button, Skeleton } from "frappe-ui";
import { onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { useReloads } from "../../field_service/lib/context.js";
import { dayLabel } from "../../field_service/lib/visit.js";
import { money, moneyCall, printUrl } from "../lib/money.js";

const props = defineProps({ name: { type: String, required: true } });
const host = useHost();
const reloads = useReloads();

const order = ref(null);
const loading = ref(true);
const failed = ref(false);
const missing = ref(false);

// A refusal (another company's order, a draft, none by that name) and a call that did not get through are told apart by the
// server's `exc_type`: Frappe rejects a refused call with its answer (field_service/lib/page_options.js).
const REFUSED = "PermissionError";
async function load() {
	loading.value = true;
	failed.value = false;
	missing.value = false;
	try {
		order.value = await moneyCall(host, "get_order", { name: props.name });
	} catch (error) {
		if (error?.exc_type === REFUSED) missing.value = true;
		else failed.value = true;
	} finally {
		loading.value = false;
	}
}

watch(() => [props.name, reloads.value], load);
onMounted(load);
</script>
