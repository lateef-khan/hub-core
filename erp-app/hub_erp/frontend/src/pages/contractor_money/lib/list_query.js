// License: MIT
// The tab and the search of a money list, kept in the address so the browser's back button keeps them (as the job list does).
// A tab that is not one of ours opens `fallback`. The search is sent to the server after the person stops typing.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { debounce } from "../../field_service/lib/debounce.js";

const SEARCH_DELAY = 300;

export function useListQuery(tabs, fallback) {
	const route = useRoute();
	const router = useRouter();

	const tab = computed(() => (tabs.some((one) => one.value === route.query.tab) ? route.query.tab : fallback));
	const search = computed(() => String(route.query.q || "").trim());
	const typed = ref(String(route.query.q || ""));

	const setQuery = (changes) => router.replace({ query: { ...route.query, ...changes } });
	const searchLater = debounce((value) => setQuery({ q: value.trim() || undefined }), SEARCH_DELAY);
	watch(typed, searchLater);

	return { tab, search, typed, chooseTab: (value) => setQuery({ tab: value }) };
}
