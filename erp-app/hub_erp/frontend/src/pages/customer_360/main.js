// License: MIT
// The Customer 360 summary, a Vue app built with frappe-ui, drawn at the top of the Customer form (public/js/customer.js):
// `hub_erp.customer_360.mount(host, customer, options)`. `options`: `call("get", { customer })` runs `get` of
// hub_erp.service.customer_360, `xcall(method, args)` runs any whitelisted method (a step asks for its draft with it),
// `openDraft(doc)` shows an unsaved document in its form, `newCase(customer, serial_no)` (the unit is left out for a case on no
// unit), `formLink(doctype, name)`, `formatDate(iso)` and `today`.
import { mountPart } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.customer_360 = { mount: (host, customer, options) => mountPart(App, host, { customer }, options) };
