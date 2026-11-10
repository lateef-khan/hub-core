// License: MIT
// What the Desk page (or the website page) gives the app: `call(method, args)` (a whitelisted call of the page's own API),
// `open(...route)` (goes to a route of a Desk page), `user`, and `storage` (the browser's, for what must survive a reload),
// `go(url, { newTab })`, `userAgent` (the browser's, for the phone's own links) and `now`. Field Service also gets `request(method, args, options)` (any whitelisted call) and `boot` (who is signed in and, for a contractor user,
// their contractors). The app asks for them here, so a test gives it fakes.
import { inject } from "vue";

export const HOST = Symbol("hub_erp.host");

export function useHost() {
	return inject(HOST);
}
