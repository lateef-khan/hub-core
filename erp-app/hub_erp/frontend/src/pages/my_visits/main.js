// License: MIT
// The technician's phone page: a Vue app built with frappe-ui. The Desk page `my-visits` calls `hub_erp.my_visits.mount`.
// `options`: `call(method, args)` runs one of hub_erp.service.phone_visit's calls, `open(task)` goes to a visit (the list with
// no task), `user`, and `storage` for the timer.
import { mountPage } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.my_visits = { mount: (host, options) => mountPage(App, host, options) };
