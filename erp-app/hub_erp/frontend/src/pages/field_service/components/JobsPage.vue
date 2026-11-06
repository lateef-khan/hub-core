<!-- License: MIT -->
<!-- The job list screen: one search box (customer, serial, claim), a company filter for a contractor user who works for more than one
company, the day tabs on a computer (a technician's phone has them in its bottom bar, App.vue; a contractor user's phone has them as a
row here, since its bar is Jobs, Orders, Invoices and More), and the list. A contractor user has the Offers tab
too, with the offers in place of jobs and no search. The tab, the search and the company are in the address, so the browser's back
button keeps them. -->
<template>
	<div class="space-y-3">
		<TextInput v-if="!offering" v-model="typed" type="search" :placeholder="__('Search customer, serial or claim')" :aria-label="__('Search jobs')">
			<template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
		</TextInput>
		<select
			v-if="companies.length > 1"
			class="w-full rounded border border-outline-gray-2 bg-surface-base px-2 py-1.5 text-sm text-ink-gray-8"
			:value="company"
			:aria-label="__('Company')"
			data-company-filter
			@change="chooseCompany($event.target.value)"
		>
			<option value="">{{ __("All companies") }}</option>
			<option v-for="name in companies" :key="name" :value="name">{{ name }}</option>
		</select>
		<TabButtons v-if="desktop" fluid :model-value="tab" :options="tabs" @update:model-value="chooseTab" />
		<div v-else-if="contractor" class="overflow-x-auto" data-day-tabs>
			<TabButtons :model-value="tab" :options="tabs" @update:model-value="chooseTab" />
		</div>
		<OfferList v-if="offering" :company="company" />
		<JobList v-else :tab="tab" :search="search" :company="company" />
	</div>
</template>

<script setup>
import { TabButtons, TextInput } from "frappe-ui";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { debounce } from "../lib/debounce.js";
import { useDesktopLayout } from "../lib/context.js";
import { OFFERS, jobTabs, tabOf } from "../lib/tabs.js";
import JobList from "./JobList.vue";
import OfferList from "./OfferList.vue";

const SEARCH_DELAY = 300;

const host = useHost();
const route = useRoute();
const router = useRouter();
const desktop = useDesktopLayout();
const contractor = Boolean(host.boot?.is_contractor);
const tabs = jobTabs(contractor).map(({ value, label }) => ({ value, label }));

const companies = host.boot?.companies ?? [];
const tab = computed(() => tabOf(route.query.tab, contractor));
const offering = computed(() => tab.value === OFFERS);
// A company that is not one of the person's is left out of the address, so the list is of all of them.
const company = computed(() => (companies.includes(route.query.company) ? route.query.company : ""));
const search = computed(() => String(route.query.q || "").trim());
const typed = ref(String(route.query.q || ""));

const setQuery = (changes) => router.replace({ query: { ...route.query, ...changes } });
const chooseTab = (value) => setQuery({ tab: value });
const chooseCompany = (value) => setQuery({ company: value || undefined });
const searchLater = debounce((value) => setQuery({ q: value.trim() || undefined }), SEARCH_DELAY);

watch(typed, searchLater);
</script>
