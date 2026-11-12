<!-- License: MIT -->
<!-- One invoice of a contractor user (`money.get_invoice`): its number, status, amount and due date; the job card (the job, its customer
and unit, and its Purchase Order); the payment card (the day, the check no., the amount, and the other invoices on the same payment);
the lines; and Download PDF (Frappe's print view). Read only. An invoice the person may not read, and one that is not there, say the
same: this invoice is not available. -->
<template>
	<div class="space-y-3">
		<Button variant="ghost" size="sm" icon-left="lucide-chevron-left" :label="__('Purchase Invoices')" :route="{ name: 'invoices' }" />
		<Skeleton v-if="loading" class="h-40 w-full rounded-lg" />
		<Alert v-else-if="missing" theme="red" :title="__('This invoice is not available.')" data-missing />
		<Alert v-else-if="failed" theme="red" :title="__('This invoice did not load.')" :primary-action="{ label: __('Try again'), onClick: load }" />
		<template v-else>
			<section class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-head>
				<div class="flex items-start justify-between gap-2">
					<h1 class="text-lg font-semibold text-ink-gray-9">{{ invoice.name }}</h1>
					<Badge :theme="invoice.status === 'Paid' ? 'green' : invoice.status === 'Overdue' ? 'red' : 'gray'" :label="__(invoice.status)" />
				</div>
				<p class="text-xl font-semibold text-ink-gray-9">{{ money(invoice.amount, invoice.currency) }}</p>
				<p class="text-sm text-ink-gray-6">{{ dayLabel(invoice.posting_date) }}<template v-if="invoice.due_date"> · {{ __("Due") }} {{ dayLabel(invoice.due_date) }}</template></p>
			</section>

			<section v-if="invoice.job" class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-job>
				<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-6">{{ __("Job") }}</h2>
				<a :href="`/field-service/${encodeURIComponent(invoice.job.task)}`" class="text-base font-medium text-ink-gray-9 hover:underline">{{ invoice.job.task }}</a>
				<p v-if="invoice.job.customer_name" class="text-sm text-ink-gray-7">{{ invoice.job.customer_name }}</p>
				<p v-if="invoice.job.unit" class="text-sm text-ink-gray-7">{{ invoice.job.unit }}</p>
				<p class="text-sm text-ink-gray-6">{{ __("Purchase Order") }} <RouterLink :to="{ name: 'order', params: { name: invoice.job.purchase_order } }" class="hover:underline">{{ invoice.job.purchase_order }}</RouterLink></p>
			</section>

			<section v-for="payment in invoice.payments" :key="payment.payment" class="space-y-1 rounded-lg border border-outline-gray-2 bg-surface-base p-3" data-payment>
				<h2 class="text-xs font-semibold uppercase tracking-wide text-ink-gray-6">{{ __("Payment") }}</h2>
				<p class="text-sm text-ink-gray-9">{{ dayLabel(payment.paid_on) }}<template v-if="payment.check_no"> · {{ __("check") }} {{ payment.check_no }}</template></p>
				<p class="text-sm text-ink-gray-7">{{ money(payment.amount, invoice.currency) }}<template v-if="payment.also_pays.length"> · {{ __("also pays") }} {{ payment.also_pays.join(", ") }}</template></p>
			</section>

			<section class="rounded-lg border border-outline-gray-2 bg-surface-base p-3">
				<h2 class="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-gray-6">{{ __("Lines") }}</h2>
				<ul class="divide-y divide-outline-gray-1">
					<li v-for="(line, index) in invoice.lines" :key="index" class="flex items-start justify-between gap-2 py-1.5 text-sm" data-line>
						<span class="min-w-0 flex-1 text-ink-gray-9">{{ line.item_name }}</span>
						<span class="text-ink-gray-6">{{ line.qty }} × {{ money(line.rate, invoice.currency) }}</span>
						<span class="w-20 text-end font-medium text-ink-gray-9">{{ money(line.amount, invoice.currency) }}</span>
					</li>
				</ul>
			</section>

			<a :href="printUrl('Purchase Invoice', invoice.name)" target="_blank" rel="noopener" class="block rounded-md border border-outline-gray-2 bg-surface-base px-3 py-2 text-center text-sm font-medium text-ink-gray-8 hover:bg-surface-gray-1">{{ __("Download PDF") }}</a>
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
import { money, moneyCall, printUrl } from "../lib/money.js";
import { dayLabel } from "../../field_service/lib/visit.js";

const props = defineProps({ name: { type: String, required: true } });
const host = useHost();
const reloads = useReloads();

const invoice = ref(null);
const loading = ref(true);
const failed = ref(false);
const missing = ref(false);

// A refusal (another company's invoice, a draft, none by that name) and a call that did not get through are told apart by the
// server's `exc_type`: Frappe rejects a refused call with its answer (lib/page_options.js).
const REFUSED = "PermissionError";
async function load() {
	loading.value = true;
	failed.value = false;
	missing.value = false;
	try {
		invoice.value = await moneyCall(host, "get_invoice", { name: props.name });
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
