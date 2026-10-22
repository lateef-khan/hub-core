// License: MIT
// What the Desk page gives the app: `call(method, args)` (a whitelisted call of the page's own API), `open(...route)` (goes
// to a route of the page), `user`, and `storage` (the browser's, for what must survive a reload), `go(url)` and `now`. The
// app asks for them here, so a test gives it fakes.
import { inject } from "vue";

export const HOST = Symbol("hub_erp.host");

export function useHost() {
	return inject(HOST);
}
