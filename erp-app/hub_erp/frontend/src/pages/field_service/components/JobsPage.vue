<!-- License: MIT -->
<!-- The job list screen: one search box (customer, serial, claim), a company filter for a contractor user who works for more than one
company, the day tabs as a row (it scrolls sideways when the screen is narrow), and the list. A contractor user has the Offers tab
too, with the offers in place of jobs and no search. An open-jobs tab shows its jobs as a list or on a map (List | Map). The tab, the
search, the company and List or Map are in the address, so the browser's back button keeps them. -->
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
		<div class="overflow-x-auto" data-day-tabs>
			<TabButtons :model-value="tab" :options="tabs" @update:model-value="chooseTab" />
		</div>
		<div v-if="mappable" class="flex justify-end" data-view-switch>
			<TabButtons :model-value="view" :options="views" @update:model-value="chooseView" />
		</div>
		<OfferList v-if="offering" :company="company" />
		<JobList v-else :tab="tab" :search="search" :company="company" :view="mappable ? view : LIST" />
	</div>
</template>

<script setup>
import { TabButtons, TextInput } from "frappe-ui";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { debounce } from "../lib/debounce.js";
import { DONE, OFFERS, jobTabs, tabOf } from "../lib/tabs.js";
import JobList from "./JobList.vue";
import OfferList from "./OfferList.vue";

const SEARCH_DELAY = 300;
const LIST = "list";
const MAP = "map";
const views = [
	{ value: LIST, label: __("List") },
	{ value: MAP, label: __("Map") },
];

const host = useHost();
const route = useRoute();
const router = useRouter();
const contractor = Boolean(host.boot?.is_contractor);
const tabs = jobTabs(contractor).map(({ value, label }) => ({ value, label }));

const companies = host.boot?.companies ?? [];
const tab = computed(() => tabOf(route.query.tab, contractor));
const offering = computed(() => tab.value === OFFERS);
// A company that is not one of the person's is left out of the address, so the list is of all of them.
const company = computed(() => (companies.includes(route.query.company) ? route.query.company : ""));
const search = computed(() => String(route.query.q || "").trim());
const view = computed(() => (route.query.view === MAP ? MAP : LIST));
// Done and Offers have no map: a finished job and an offer show no address.
const mappable = computed(() => !offering.value && tab.value !== DONE);
const typed = ref(String(route.query.q || ""));

const setQuery = (changes) => router.replace({ query: { ...route.query, ...changes } });
const chooseTab = (value) => setQuery({ tab: value });
const chooseCompany = (value) => setQuery({ company: value || undefined });
const chooseView = (value) => setQuery({ view: value === MAP ? MAP : undefined });
const searchLater = debounce((value) => setQuery({ q: value.trim() || undefined }), SEARCH_DELAY);

watch(typed, searchLater);
</script>
