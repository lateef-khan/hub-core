// License: MIT
// The tab and the search of a money list, kept in the address so the browser's back button keeps them (as the job list does).
// A tab that is not one of ours opens `fallback`. The search is the shared one (shared/use_search.js).
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useSearch } from "../../../shared/use_search.js";

export function useListQuery(tabs, fallback) {
	const route = useRoute();
	const router = useRouter();
	const { search, typed } = useSearch();

	const tab = computed(() => (tabs.some((one) => one.value === route.query.tab) ? route.query.tab : fallback));
	const chooseTab = (value) => router.replace({ query: { ...route.query, tab: value } });

	return { tab, search, typed, chooseTab };
}
