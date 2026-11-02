// License: MIT
// Whether the screen is wide enough for the sidebar layout. Below it the page is the phone's: the bottom tabs.
import { onBeforeUnmount, ref } from "vue";

const WIDE = "(min-width: 768px)";

export function useDesktop(matchMedia = window.matchMedia?.bind(window)) {
	const query = matchMedia?.(WIDE);
	const desktop = ref(Boolean(query?.matches));
	const changed = (event) => {
		desktop.value = event.matches;
	};
	query?.addEventListener?.("change", changed);
	onBeforeUnmount(() => query?.removeEventListener?.("change", changed));
	return desktop;
}
