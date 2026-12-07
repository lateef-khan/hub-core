// License: MIT
// The Traces page, a Vue app built with the framework's UI kit, drawn by the Desk page hub_erp/page/traces/:
// `hub_erp.traces.mount(host, options)`, then `show(route)` on each `on_page_show`. `options`: `call(method, args)` runs a
// method of hub_erp.traces.api and rejects with the framework's `CallError`; `notPermitted()` shows the framework's own
// "not permitted" screen; `openErrorLog(traceId)` opens the Error Log list of one run's or call's errors, by the framework's
// request id (lib/runs.js `errorLogId`); `site`, the site's name, keys the browser's cache and the saved views, with `user`;
// `assets`, the path the page's other files are served from, DuckDB's in its duckdb/ and Perspective's in its perspective/
// (built by assets.mjs); `opfs()` gives the browser's private file system. A test can also give `startDuck(base)`
// (lib/duck.js) and `download(url)` (lib/download.js).
import { mountPage } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.traces = { mount: (host, options) => mountPage(App, host, options) };
