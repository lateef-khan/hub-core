// License: MIT
// The Customer 360 page: a Vue app built with frappe-ui. The Desk page `customer-360` calls `hub_erp.customer_360.mount`.
// `options`: `call(method, args)` runs `find` or `get` of hub_erp.service.customer_360, `xcall(method, args)` runs any whitelisted
// method (a step asks for its draft with it), `openDraft(doc)` shows an unsaved document in its form, `open(customer)` goes to
// a customer's page, `newCase(customer, serial_no)` (the unit is left out for a case on no unit), `formLink(doctype, name)`,
// `formatDate(iso)` and `today`.
import { mountPage } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.customer_360 = { mount: (host, options) => mountPage(App, host, options) };
