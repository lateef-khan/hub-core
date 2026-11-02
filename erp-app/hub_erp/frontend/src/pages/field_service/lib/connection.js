// License: MIT
// There is no offline mode: when the browser says it is offline, the page shows a red bar, and Retry reads the screen again.
import { onBeforeUnmount, ref } from "vue";

export function useConnection(target = window) {
	const offline = ref(target.navigator ? !target.navigator.onLine : false);
	const reloads = ref(0);
	const update = () => {
		offline.value = !target.navigator.onLine;
	};
	target.addEventListener("online", update);
	target.addEventListener("offline", update);
	onBeforeUnmount(() => {
		target.removeEventListener("online", update);
		target.removeEventListener("offline", update);
	});
	return {
		offline,
		// Screens watch `reloads` (lib/context.js) and read their data again when it changes.
		reloads,
		retry() {
			update();
			reloads.value += 1;
		},
	};
}
