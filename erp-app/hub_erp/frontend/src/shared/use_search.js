// License: MIT
// The search of a page (docs/erp-app/search/who-asks.md, "On a screen"): what the person types is kept in the address (`q`) once they stop
// typing, so the browser's back button keeps it, and only the answer to the newest search is shown. The Desk's search box
// (public/js/search/search_box.js) keeps the same wait.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

// The pause after the last key before the search is sent.
export const SEARCH_WAIT_MS = 300;

// Waits for `ms` after the last call, so a search box does not call the server on each key.
export function debounce(fn, ms) {
	let timer = null;
	const run = (...args) => {
		clearTimeout(timer);
		timer = setTimeout(() => fn(...args), ms);
	};
	run.cancel = () => clearTimeout(timer);
	return run;
}

// A counter of reads: `next()` starts one and gives its ticket, `latest()` is the ticket of the last one started, and
// `isNewest(ticket)` says no read started since. An answer whose ticket is not the newest is for a search the person has left.
export function newest() {
	let last = 0;
	return { next: () => ++last, latest: () => last, isNewest: (ticket) => ticket === last };
}

// The search in the address: `typed` is the box's text, `search` the text sent, trimmed.
export function useSearch() {
	const route = useRoute();
	const router = useRouter();

	const search = computed(() => String(route.query.q || "").trim());
	const typed = ref(String(route.query.q || ""));
	const send = debounce((value) => router.replace({ query: { ...route.query, q: value.trim() || undefined } }), SEARCH_WAIT_MS);

	watch(typed, send);

	return { search, typed };
}
