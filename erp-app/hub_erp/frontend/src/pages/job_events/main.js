// License: MIT
// The Job Events page, a Vue app built with the framework's UI kit, drawn by the Desk page hub_erp/page/job_events/:
// `hub_erp.job_events.mount(host, options)`, then `show(route)` on each `on_page_show`. `options`: `call(method, args)` runs a
// method of hub_erp.job_events.api and rejects with the framework's `CallError`; `notPermitted()` shows the framework's own
// "not permitted" screen; `openErrorLog(job, from, to)` opens the Error Log list of a job's errors between two moments
// (milliseconds); `site`, the site's name, keys the browser's cache; `assets`, the path DuckDB's files are served from (built
// by assets.mjs); `opfs()` gives the browser's private file system. A test can also give `startDuck(assets)` (lib/duck.js) and
// `download(url)` (lib/download.js).
import { mountPage } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.job_events = { mount: (host, options) => mountPage(App, host, options) };
