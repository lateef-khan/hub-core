// License: MIT
// What found each row of a list's one search box, drawn with the framework's UI kit: a part of the list page, not a page of its
// own (public/js/search/list_search.js, docs/erp-app/search/list-search.md). `hub_erp.list_search_why.mount(host, rows, options)`
// draws one app in `host` that puts each row's line into its place in the list: `rows` is `[{target, reasons}]`, `target` the
// empty line under the row and `reasons` what the server's `find` gave for that row. `options.formLink(doctype, name)` is a form's address.
import { mountPart } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.list_search_why = { mount: (host, rows, options) => mountPart(App, host, { rows }, options) };
