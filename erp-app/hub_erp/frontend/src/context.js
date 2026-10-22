// License: MIT
// What the Desk page gives the app: `call(method, args)` (a call to hub_erp.service.phone_visit), `open(task)` (the route of
// a visit, or of the list when no task), `user` and `storage` (where the timer is kept). The app asks for them here, so a test
// gives it fakes.
import { inject } from "vue";

export const HOST = Symbol("hub_erp.my_visits");

export function useHost() {
	return inject(HOST);
}
