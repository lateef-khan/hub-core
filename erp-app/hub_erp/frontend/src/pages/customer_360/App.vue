<!-- License: MIT -->
<!-- The page: the search box, and for the customer in the route their header and three cards. The route is `[customer, count]`:
     the count is how many times the Desk page showed it, which makes the page read the customer again (see customer_360.js). -->
<template>
	<div class="flex w-full flex-col gap-4 py-3 text-ink-gray-8">
		<SearchBox />
		<p v-if="!customer" class="py-8 text-center text-sm text-ink-gray-6">
			{{ __("Search for a customer to see their machines, cases and history.") }}
		</p>
		<Alert
			v-else-if="failed"
			theme="red"
			:title="__('This customer could not be shown.')"
			:primary-action="{ label: __('Try again'), onClick: load }"
		/>
		<div v-else-if="!data" class="grid gap-4 lg:grid-cols-3" aria-busy="true">
			<Skeleton v-for="n in 3" :key="n" class="h-56 w-full rounded-xl" />
		</div>
		<template v-else>
			<CustomerHeader :data="data" />
			<p v-if="data.hidden.length" class="text-sm text-ink-gray-6">
				{{ __("Not shown, because your roles cannot read it") }}: {{ data.hidden.map((doctype) => __(doctype)).join(", ") }}.
			</p>
			<div class="grid items-start gap-4 lg:grid-cols-[minmax(220px,1fr)_minmax(0,2fr)_minmax(220px,1fr)]">
				<NowCard :data="data" />
				<MachinesCard :data="data" />
				<HistoryCard :data="data" />
			</div>
		</template>
	</div>
</template>

<script setup>
import { Alert, Skeleton } from "frappe-ui";
import { computed, onMounted, ref } from "vue";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import CustomerHeader from "./components/CustomerHeader.vue";
import HistoryCard from "./components/HistoryCard.vue";
import MachinesCard from "./components/MachinesCard.vue";
import NowCard from "./components/NowCard.vue";
import SearchBox from "./components/SearchBox.vue";

const props = defineProps({ route: { type: Array, default: () => [] } });
const host = useHost();
const customer = computed(() => props.route[0] || "");
const data = ref(null);
const failed = ref(false);
// `latest` drops the answer of a customer the person has moved on from.
let latest = 0;

async function load() {
	const mine = ++latest;
	data.value = null;
	failed.value = false;
	if (!customer.value) return;
	try {
		const found = await host.call("get", { customer: customer.value });
		if (mine === latest) data.value = found;
	} catch {
		if (mine === latest) failed.value = true;
	}
}

onMounted(load);
</script>
