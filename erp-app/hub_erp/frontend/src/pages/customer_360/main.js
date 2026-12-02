// License: MIT
// The Customer 360 summary, a Vue app built with the framework's UI kit, drawn at the top of the Customer form (public/js/customer.js):
// `hub_erp.customer_360.mount(host, customer, options)`. `options`: `call(method, args)` runs a method of
// hub_erp.service.customer_360 (`get` first; `machines_page` and `history_page` read the long lists a page at a time),
// `xcall(method, args)` runs any whitelisted method (a step asks for its draft with it),
// `openDraft(doc)` shows an unsaved document in its form, `registerSerial(customer, onDone)` opens the Register dialog for the customer
// (`onDone` runs after it saved), `newCase(customer, serial_no)` (the unit is left out for a case on no
// unit), `formLink(doctype, name)`, `formatDate(iso)` and `today`.
import { mountPart } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.customer_360 = { mount: (host, customer, options) => mountPart(App, host, { customer }, options) };
