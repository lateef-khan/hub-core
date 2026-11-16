// License: MIT
// The page's one store (store.js) for a Vue app's `VueQueryPlugin`. Vue Query's `useQuery` starts watching a query only
// through the store's `isRestoring` ref, which the plain store of query-core has not got; without it nothing is read.
import { ref } from "vue";

import { sharedClient } from "./store.js";

export function vueClient() {
	const client = sharedClient();
	client.isRestoring ??= ref(false);
	return client;
}
