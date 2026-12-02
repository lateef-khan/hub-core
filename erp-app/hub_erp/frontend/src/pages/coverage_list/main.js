// License: MIT
// The coverage of a unit as a framework UI kit list, one row per component: a part of the Desk forms and the Register dialog that show
// a coverage (public/js/service_coverage.js), not a page of its own. `hub_erp.coverage_list.mount(host, rows, options)` draws the
// `rows` of a coverage view (`hub_erp.service.coverage.view`); `options.formatDate(iso)` writes a day as the user's date and `options.formatNumber(n)` a whole number as the user's number.
import { mountPart } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.coverage_list = { mount: (host, rows, options) => mountPart(App, host, { rows }, options) };
