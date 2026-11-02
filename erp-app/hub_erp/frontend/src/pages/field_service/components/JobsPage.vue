<!-- License: MIT -->
<!-- The job list screen: one search box (customer, serial, claim), the day tabs on a computer (a phone has them in its bottom bar,
App.vue), and the list. The tab and the search are in the address, so the browser's back button keeps them. -->
<template>
	<div class="mx-auto w-full max-w-3xl space-y-3 px-3 py-3">
		<TextInput v-model="typed" type="search" :placeholder="__('Search customer, serial or claim')" :aria-label="__('Search jobs')">
			<template #prefix><span class="lucide-search size-4 text-ink-gray-5" /></template>
		</TextInput>
		<TabButtons v-if="desktop" fluid :model-value="tab" :options="tabs" @update:model-value="chooseTab" />
		<JobList :tab="tab" :search="search" />
	</div>
</template>

<script setup>
import { TabButtons, TextInput } from "frappe-ui";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { __ } from "../../../shared/i18n.js";
import { debounce } from "../lib/debounce.js";
import { useDesktopLayout } from "../lib/context.js";
import { jobTabs, tabOf } from "../lib/tabs.js";
import JobList from "./JobList.vue";

const SEARCH_DELAY = 300;

const route = useRoute();
const router = useRouter();
const desktop = useDesktopLayout();
const tabs = jobTabs().map(({ value, label }) => ({ value, label }));

const tab = computed(() => tabOf(route.query.tab));
const search = computed(() => String(route.query.q || "").trim());
const typed = ref(String(route.query.q || ""));

const setQuery = (changes) => router.replace({ query: { ...route.query, ...changes } });
const chooseTab = (value) => setQuery({ tab: value });
const searchLater = debounce((value) => setQuery({ q: value.trim() || undefined }), SEARCH_DELAY);

watch(typed, searchLater);
</script>
