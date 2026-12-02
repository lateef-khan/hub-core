// License: MIT
// A headless-browser check of the shop's finished good filter (public/js/shop_finished_good_filter.js) against Webshop's own
// product list script.
//
// The filter changes four methods of Webshop's `ProductView`, one class (`ProductSearch`) and `frappe.call`. Webshop's
// `version-16` branch has no tags, so an update can change any of them without a notice. This check loads Webshop's
// real `views.js`, `grid.js`, `list.js`, `search.js` and `all-products/index.js` from a checkout, then the filter's
// script, in one page, with a stand-in for the server. It ticks a finished good and counts the cards. It also checks the
// drawing cards above the list (shop_drawing_cards.js): one card, the carousel and its one-time hint, and the
// "See it on the drawing" link on a part's page. And it checks the scrolling list of parts (shop_grid.bundle.js): the bundle is
// built here with Vite, from the same files the framework builds, and the list is scrolled, counted, left and come back to.
//
//   git clone --depth 1 --branch version-16 https://github.com/frappe/webshop /tmp/webshop
//   WEBSHOP_DIR=/tmp/webshop npm run check:shop
//
// Chrome is the browser: Google Chrome on the PATH's usual places, or CHROME_PATH.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url));
const app = resolve(here, "..");
const webshopDir = process.env.WEBSHOP_DIR;
if (!webshopDir) {
	console.error("Set WEBSHOP_DIR to a checkout of frappe/webshop (branch version-16).");
	process.exit(2);
}
const read = (...parts) => readFileSync(join(...parts), "utf8");
const webshopJs = (name) => read(webshopDir, "webshop/public/js/product_ui", name);
const jquery = read(dirname(createRequire(import.meta.url).resolve("jquery")), "jquery.min.js");

// A bundle of public/js, built as the framework's `bench build` builds it (a classic script): the scrolling list (with Vue in it), and the one
// door to the server (hub_data.bundle.js), which the filter's calls go through. Vite and the Vue plugin are the framework UI kit pages'
// (frontend/, `npm ci` there first).
async function buildBundle(entry, name) {
	const frontend = join(app, "frontend");
	const modules = join(frontend, "node_modules");
	const { build } = await import(pathToFileURL(join(modules, "vite/dist/node/index.js")));
	const vue = (await import(pathToFileURL(join(modules, "@vitejs/plugin-vue/dist/index.mjs")))).default;
	const built = await build({
		root: frontend,
		configFile: false,
		logLevel: "error",
		plugins: [vue()],
		resolve: { dedupe: ["vue", "@tanstack/vue-virtual"] },
		define: { "process.env.NODE_ENV": '"production"', __VUE_OPTIONS_API__: "true", __VUE_PROD_DEVTOOLS__: "false" },
		build: { write: false, minify: true, lib: { entry: join(app, "hub_erp/public/js", entry), formats: ["iife"], name } },
	});
	return [built].flat()[0].output[0].code;
}
const gridBundle = await buildBundle("shop_grid.bundle.js", "hubErpShopGrid");
const dataBundle = await buildBundle("hub_data.bundle.js", "hubErpData");

// --- What the server would answer --------------------------------------------------------------------------------

const PAGE = 24;
const PARTS = Array.from({ length: 30 }, (_, n) => `P-${String(n + 1).padStart(2, "0")}`);
// code: [name, the groups it sits in from the top down, parts]. The groups are an example (here a brand, then a type);
// the tree is whatever levels the company sets, so a run takes a LEVELS shape and shows the last groups of each path.
const FINISHED_GOODS = {
	F63: ["F63", ["Sole", "Treadmills"], PARTS.slice(0, 5)],
	F80: ["F80", ["Sole", "Treadmills"], PARTS.slice(3, 8)],
	E25: ["E25", ["Sole", "Ellipticals"], PARTS.slice(10, 12)],
	XT: ["XT385", ["Spirit", "Treadmills"], PARTS.slice(20, 23)],
	// Two machines whose names differ only at the end, and are too long for the filter column on one line. They have no parts.
	LB: ["Treadmill Recumbent Spirit 7.0R Blk", ["Spirit", "Treadmills"], []],
	LR: ["Treadmill Recumbent Spirit 7.0R", ["Spirit", "Treadmills"], []],
};
const LEVELS = { two: ["brand", "item_group"], one: ["item_group"] };
// A script's own "</script>", escaped so it does not end the page's <script> tag early.
const SCRIPT_END = String.raw`<\/script>`;
// The finished goods with a drawing in the shop: code -> drawing title. E25 and XT have none.
const DRAWINGS = { F63: "F63-YT101", F80: "F80-YT201" };
const NAMED = { 0: "Belt", 3: "Belt, long" };
const NAMES = Object.fromEntries(PARTS.map((code, n) => [code, NAMED[n] ?? `Part ${n + 1}`]));
// A big list, for the scrolling checks: `size` parts with no machine picked.
const manyParts = (size) => Array.from({ length: size }, (_, n) => `M-${String(n + 1).padStart(3, "0")}`);

const groupsOf = (finished_good, levels) => finished_good[1].slice(-levels.length);

function finishedGoodRow(finished_good, code, levels) {
	return { value: code, label: finished_good[0], group: groupsOf(finished_good, levels).join(" > ") };
}

function nodes({ path, query, start }, enabled, levels) {
	if (!enabled) return { enabled: false };
	const picked = JSON.parse(path || "[]");
	const rows = Object.entries(FINISHED_GOODS).filter(([code, finished_good]) => {
		if (query) return `${code} ${finished_good[0]}`.toLowerCase().includes(query.toLowerCase());
		return picked.every((value, depth) => groupsOf(finished_good, levels)[depth] === value);
	});
	const answer = { enabled: true, label: "Find parts for your finished good", levels };
	if (!query && picked.length < levels.length) {
		const counts = {};
		for (const [, finished_good] of rows) {
			const group = groupsOf(finished_good, levels)[picked.length];
			counts[group] = (counts[group] || 0) + 1;
		}
		return { ...answer, kind: "groups", nodes: Object.entries(counts).map(([value, count]) => ({ value, count })), has_more: false };
	}
	return {
		...answer,
		kind: "finished_goods",
		nodes: rows.slice(Number(start) || 0, (Number(start) || 0) + 50).map(([code, finished_good]) => finishedGoodRow(finished_good, code, levels)),
		has_more: false,
	};
}

// Without a finished good filter, search.py adds no `total_count` and reads no `finished good` key: the answer is Webshop's own.
function listing(args, enabled, size) {
	const filters = args.query_args.field_filters || {};
	let codes = size ? manyParts(size) : PARTS;
	if (enabled && filters.finished_good?.length) {
		codes = PARTS.filter((code) => filters.finished_good.some((finished_good) => FINISHED_GOODS[finished_good][2].includes(code)));
	}
	const term = (args.query_args.search || "").toLowerCase();
	const nameOf = (code) => NAMES[code] ?? `Machine part ${code}`;
	if (term) codes = codes.filter((code) => `${code} ${nameOf(code)}`.toLowerCase().includes(term));
	const start = args.query_args.from_filters ? 0 : Number(args.query_args.start) || 0;
	const page = codes.slice(start, start + PAGE);
	const result = {
		items: page.map((code) => ({ item_code: code, web_item_name: nameOf(code), route: code.toLowerCase() })),
		filters: {},
		settings: { products_per_page: PAGE },
		items_count: codes.length - start,
		discounts: [],
	};
	return enabled ? { ...result, total_count: codes.length } : result;
}

function server(method, args, enabled, levels, size) {
	if (method.endsWith("get_finished_good_nodes")) return nodes(args, enabled, levels);
	if (method.endsWith("get_finished_good_names")) {
		return JSON.parse(args.codes).map((code) => ({ value: code, label: FINISHED_GOODS[code][0] }));
	}
	if (method.endsWith("get_product_filter_data")) return listing(args, enabled, size);
	if (method === "webshop.templates.pages.product_search.search") {
		const term = args.query.toLowerCase();
		const hits = PARTS.filter((code) => `${code} ${NAMES[code]}`.toLowerCase().includes(term)).slice(0, 10);
		return { product_results: hits.map((code) => ({ item_code: code, web_item_name: NAMES[code], route: code.toLowerCase() })), category_results: [] };
	}
	if (method.endsWith("get_finished_goods_for_part")) {
		const rows = Object.entries(FINISHED_GOODS).filter(([, finished_good]) => finished_good[2].includes(args.item_code));
		return { total: rows.length, nodes: rows.map(([code, finished_good]) => finishedGoodRow(finished_good, code, levels)), has_more: false };
	}
	if (method.endsWith("shop_drawings")) {
		return JSON.parse(args.finished_goods)
			.filter((code) => DRAWINGS[code])
			.map((code) => ({ finished_good: code, finished_good_name: FINISHED_GOODS[code][0], title: DRAWINGS[code], image: "", url: `/parts-diagram/${code}` }));
	}
	if (method.endsWith("shop_drawings_for_part")) {
		// P-04 is callout 37 on F63's drawing; F80's drawing does not show it.
		return args.item_code === "P-04" ? { F63: { title: DRAWINGS.F63, callouts: ["37"], url: "/parts-diagram/F63?drawing=F63-YT101#37" } } : {};
	}
	throw new Error(`Unexpected call ${method}`);
}

// --- The page: Webshop's markup, the framework's globals as stand-ins, Webshop's scripts, then the filter ------------------

const prelude = `
	window.__ = (text, values) => (values || []).reduce((out, value, n) => out.replace("{" + n + "}", value), text);
	window.cint = (value) => parseInt(value, 10) || 0;
	window.format_number = (value) => Number(value).toLocaleString("en-US");
	window.in_list = (list, value) => list.includes(value);
	window.frappe = {
		ready: (fn) => $(fn),
		provide: (namespace) => namespace.split(".").reduce((scope, part) => (scope[part] ||= {}), window),
		get_abbr: (text) => String(text).slice(0, 2).toUpperCase(),
		utils: {
			get_query_params: () => Object.fromEntries(new URLSearchParams(location.search)),
			get_url_from_dict: (params) => new URLSearchParams(params).toString(),
			debounce: (fn, wait) => { let timer; return function (...args) { clearTimeout(timer); timer = setTimeout(() => fn.apply(this, args), wait); }; },
			escape_html: (text) => $("<div>").text(text).html(),
		},
		call: (opts) => {
			const answer = window.__serverCall(opts.method, opts.args || {}).then((message) => ({ message }));
			if (opts.callback) answer.then(opts.callback);
			return answer;
		},
	};
	// A website page has no Desk \`frappe.call\` of its own: Hub Core's calls go out with \`fetch\` (data/call.js), to the same stand-in.
	window.fetch = async (url, init = {}) => {
		const [path, query] = String(url).split("?");
		const args = init.body ? JSON.parse(init.body) : Object.fromEntries(new URLSearchParams(query || ""));
		const message = await window.__serverCall(path.split("/api/method/").pop(), args);
		return { ok: true, status: 200, json: async () => ({ message }) };
	};
	window.webshop = { webshop: { shopping_cart: { bind_add_to_cart_action() {} }, wishlist: { bind_wishlist_action() {} } } };
`;

function pageHtml(kind, cardHeight) {
	const body =
		kind === "part"
			? `<div class="item-main"><p class="product-code"><span class="product-item-group">Parts</span><span class="product-item-code">Item Code:</span>
					<span itemprop="name">P-04</span></p><div class="product-description"></div></div>`
			: `<div class="page_content"><div class="row">
					<div id="product-listing" class="col-12 order-2 col-md-9"></div>
					<div class="col-12 order-1 col-md-3">
						<div class="collapse d-md-block" id="product-filters"><div class="title-section"><div class="filters-title">Filters</div></div></div>
					</div>
				</div></div>`;
	const scripts = [
		jquery,
		prelude,
		dataBundle,
		// The shop opens its list as a grid: Webshop shows a list when the browser has stored no view.
		read(app, "hub_erp/public/js/shop_grid_view.js"),
		...["views.js", "grid.js", "list.js", "search.js"].map(webshopJs),
		read(app, "hub_erp/public/js/shop_drawing_cards.js"),
		gridBundle,
		read(app, "hub_erp/public/js/search/search_box.js"),
		read(app, "hub_erp/public/js/shop_finished_good_filter.js"),
		kind === "part" ? "" : read(webshopDir, "webshop/www/all-products/index.js"),
	];
	// Bootstrap's grid, as Webshop's page uses it, and a card as tall as the test asks: the filter column sits left of a list.
	const grid = `.row { display: flex; flex-wrap: wrap; } .col-12 { flex: 0 0 100%; } .order-1 { order: 1; } .order-2 { order: 2; } @media (min-width: 768px) { .col-md-3 { flex: 0 0 25%; max-width: 25%; } .col-md-9 { flex: 0 0 75%; max-width: 75%; } } .item-card { flex: 0 0 33%; min-height: ${cardHeight}px; }`;
	const css = grid + "@media (max-width: 767.98px) { .d-md-block, #product-filters { display: none; } #product-filters.show { display: block; } } .d-md-none { display: none; } @media (max-width: 767.98px) { .d-md-none { display: block; } }";
	return `<!doctype html><html><head><style>${read(app, "hub_erp/public/css/shop_finished_good_filter.css")}${read(app, "hub_erp/public/css/shop_grid.css")}${css}</style></head><body>${body}${scripts
		.map((code) => `<script>${code.replaceAll("</script>", SCRIPT_END)}</script>`)
		.join("")}</body></html>`;
}

// --- The checks --------------------------------------------------------------------------------------------------

const browser = await chromium.launch(
	process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" },
);
let failed = 0;
const pageErrors = [];

async function open({ enabled = true, levels = LEVELS.two, kind = "list", width = 1280, height = 2400, path = "/all-products", reducedMotion = "no-preference", size = 0, cardHeight = 60, failOnce = false } = {}) {
	const context = await browser.newContext({ viewport: { width, height }, reducedMotion });
	const page = await context.newPage();
	page.on("pageerror", (error) => pageErrors.push(error.message));
	if (process.env.DEBUG) page.on("console", (message) => console.log(`     [page] ${message.text()}`));
	let refused = false;
	await page.exposeFunction("__serverCall", (method, args) => {
		// The call for the second page fails once, as a dropped connection does.
		if (failOnce && !refused && method.endsWith("get_product_filter_data") && Number(args.query_args.start) >= PAGE) {
			refused = true;
			throw new Error("offline");
		}
		return server(method, args, enabled, levels, size);
	});
	// The framework answers a page with `no-store`, which turns off the browser's back-forward cache: Back loads the page again.
	await page.route("http://shop.test/**", (route) =>
		route.fulfill({ contentType: "text/html", headers: { "cache-control": "no-store" }, body: pageHtml(kind, cardHeight) }),
	);
	await page.goto(`http://shop.test${path}`);
	return page;
}

// Webshop draws both views and hides one; count the grid's.
const gridCards = (page) => page.locator("#products-grid-area .item-card").count();
// The scrolling list's count over the list; Webshop's own corner (the page with no finished good filter) is `paging`.
const count = (page) => page.locator(".shop-grid-count").innerText();
const paging = (page) => page.locator(".product-paging-area .col-3").innerText();

async function check(name, run) {
	if (process.env.ONLY && !name.includes(process.env.ONLY)) return;
	try {
		pageErrors.length = 0;
		await run();
		assert.deepEqual(pageErrors, [], "the page raised an error");
		console.log(`ok   ${name}`);
	} catch (error) {
		failed += 1;
		const onPage = pageErrors.length ? `\n     page errors: ${pageErrors.join("; ")}` : "";
		console.log(`FAIL ${name}\n     ${error.message.replaceAll("\n", "\n     ")}${onPage}`);
	}
}

await check("nothing ticked: the first page of all the parts, with the count", async () => {
	const page = await open();
	// 24 parts come first and the next 6 are asked for at once, since they are within the list's look-ahead: all 30 are drawn on this tall screen.
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 30);
	assert.equal(await count(page), "30 parts");
	await page.context().close();
});

await check("one level (for example a group tree flattened to its last group): ticking F80 lists its 5 parts", async () => {
	const page = await open({ levels: LEVELS.one });
	await page.waitForSelector(".finished-good-filter .fgf-toggle");
	assert.deepEqual(await page.locator(".fgf-tree > .fgf-group .fgf-name").allInnerTexts(), ["Treadmills", "Ellipticals"]);
	await page.locator('.fgf-group[data-value="Treadmills"] > .fgf-toggle').click();
	await page.waitForSelector('.fgf-box[value="F80"]');
	await page.locator('.fgf-box[value="F80"]').check();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 5);
	assert.equal(await count(page), "5 parts");
	assert.deepEqual(JSON.parse(new URL(page.url()).searchParams.get("field_filters")), { finished_good: ["F80"] });
	await page.context().close();
});

await check("two levels (for example brand, type) and the finished good: ticking F63 lists its 5 parts", async () => {
	const page = await open();
	await page.waitForSelector(".finished-good-filter .fgf-toggle");
	assert.deepEqual(await page.locator(".fgf-tree > .fgf-group .fgf-name").allInnerTexts(), ["Sole", "Spirit"]);
	await page.locator('.fgf-group[data-value="Sole"] > .fgf-toggle').click();
	await page.waitForSelector('.fgf-group[data-value="Treadmills"]');
	await page.locator('.fgf-group[data-value="Treadmills"] > .fgf-toggle').click();
	await page.locator('.fgf-box[value="F63"]').check();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 5);
	assert.equal(await count(page), "5 parts");
	assert.deepEqual(JSON.parse(new URL(page.url()).searchParams.get("field_filters")), { finished_good: ["F63"] });
	assert.equal(await page.locator(".fgf-chip").count(), 1);
	await page.context().close();
});

await check("a second finished good adds its parts; P-04 and P-05 are on both and show once", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ finished_good: ["F63"] })) });
	await page.waitForSelector(".fgf-chip");
	assert.equal(await page.locator(".fgf-chip").innerText(), "F63 ×");
	await page.locator('.fgf-group[data-value="Sole"] > .fgf-toggle').click();
	await page.locator('.fgf-group[data-value="Treadmills"] > .fgf-toggle').click();
	await page.locator('.fgf-box[value="F80"]').check();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 8);
	assert.equal(await count(page), "8 parts");
	await page.context().close();
});

await check("the search box searches inside the pick only", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ finished_good: ["F63"] })) });
	await page.waitForSelector("#products-grid-area .item-card");
	await page.fill("#search-box", "belt");
	// P-01 "Belt" and P-04 "Belt, long" are on F63; no other part is named Belt.
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 2);
	assert.equal(await count(page), "2 parts");
	assert.equal(new URL(page.url()).searchParams.get("search"), "belt");
	assert.equal(await page.inputValue("#search-box"), "belt");
	await page.context().close();
});

await check("a search that matches nothing in the pick says so, and clearing it shows the pick again", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ finished_good: ["F63"] })) });
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 5);
	await page.fill("#search-box", "zzz");
	await page.waitForFunction(() => new URL(location.href).searchParams.get("search") === "zzz");
	await page.waitForSelector(".shop-no-parts");
	assert.equal(await page.locator(".shop-no-parts h3").innerText(), "No parts fit F63 and match \u201czzz\u201d");
	assert.equal(await page.locator(".shop-grid-count").count(), 0);
	await page.fill("#search-box", "");
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 5);
	assert.equal(await count(page), "5 parts");
	await page.context().close();
});

const picking = (...codes) => "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ finished_good: codes }));
const openSpiritTreadmills = async (page) => {
	await page.locator('.fgf-group[data-value="Spirit"] > .fgf-toggle').click();
	await page.locator('.fgf-group[data-value="Treadmills"] > .fgf-toggle').click();
	await page.waitForSelector('.fgf-box[value="LB"]');
};
const box = async (locator) => (await locator.boundingBox()) ?? assert.fail("the element is not on screen");

await check("a machine row: the name, then the model number on its own small line under it, with nothing under the checkbox", async () => {
	const page = await open();
	await page.waitForSelector(".finished-good-filter .fgf-toggle");
	await openSpiritTreadmills(page);
	const row = page.locator(".fgf-finished-good", { has: page.locator('.fgf-box[value="LB"]') });
	const checkbox = await box(row.locator(".fgf-box"));
	const name = await box(row.locator(".fgf-label"));
	const model = await box(row.locator(".fgf-model"));
	assert.equal(await row.locator(".fgf-model").innerText(), "LB");
	assert.ok(model.y >= name.y + name.height - 1, "the model number is under the name");
	assert.ok(Math.abs(model.x - name.x) <= 1, `the model number starts at ${model.x}, the name at ${name.x}`);
	assert.ok(name.x >= checkbox.x + checkbox.width, "the name is beside the checkbox, not under it");
	assert.ok(model.height < name.height, "the model number is the smaller line");
	await page.context().close();
});

await check("a machine row shows the whole name: a long one wraps and is not cut with an ellipsis", async () => {
	const page = await open({ width: 800 });
	await page.waitForSelector(".finished-good-filter .fgf-toggle");
	await openSpiritTreadmills(page);
	const label = page.locator('.fgf-finished-good:has(.fgf-box[value="LB"]) .fgf-label');
	assert.equal(await label.innerText(), "Treadmill Recumbent Spirit 7.0R Blk");
	const shape = await label.evaluate((element) => {
		const style = getComputedStyle(element);
		return { cut: style.textOverflow === "ellipsis" || element.scrollWidth > element.clientWidth || element.scrollHeight > element.clientHeight, lines: element.getBoundingClientRect().height / (Number.parseFloat(style.fontSize) * 1.2) };
	});
	assert.equal(shape.cut, false);
	assert.ok(shape.lines > 1.5, `the name takes ${shape.lines} lines: the column is narrow enough that it must wrap`);
	await page.context().close();
});

await check("chosen machines: a one-line slot that is always there, and picking a machine never moves the list", async () => {
	const page = await open();
	await page.waitForSelector(".finished-good-filter .fgf-toggle");
	await openSpiritTreadmills(page);
	const slot = page.locator(".fgf-picked");
	assert.equal(await slot.isVisible(), true);
	assert.equal(await slot.innerText(), "No machine picked");
	const before = { slot: await box(slot), tree: await box(page.locator(".fgf-tree")) };
	for (const code of ["LB", "LR", "XT"]) {
		await page.locator(`.fgf-box[value="${code}"]`).check();
		await page.waitForSelector(`.fgf-chip[data-code="${code}"]`);
		const now = { slot: await box(slot), tree: await box(page.locator(".fgf-tree")) };
		assert.equal(now.slot.height, before.slot.height, "the slot keeps its height");
		assert.equal(now.tree.y, before.tree.y, `the list moved after ${code}`);
	}
	assert.equal(await page.locator(".fgf-none").count(), 0);
	// All three chips are in one line, and the line scrolls sideways; the newest chip was scrolled into view.
	const tops = await page.locator(".fgf-chip").evaluateAll((chips) => chips.map((chip) => chip.getBoundingClientRect().top));
	assert.equal(new Set(tops).size, 1, "the chips are in one line");
	const line = await slot.evaluate((element) => ({ wide: element.scrollWidth > element.clientWidth, shown: element.getBoundingClientRect() }));
	assert.equal(line.wide, true, "the chips do not fit, so they scroll");
	const newest = await box(page.locator('.fgf-chip[data-code="XT"]'));
	assert.ok(newest.x + newest.width <= line.shown.right + 1 && newest.x >= line.shown.left - 1, "the newest chip is in view");
	assert.equal(await page.locator(".fgf-chip").count(), 3);
	await page.context().close();
});

await check("chosen machines: a fade shows only on the side that has hidden chips", async () => {
	const page = await open({ path: picking("LB", "LR", "XT") });
	await page.waitForSelector(".fgf-chip");
	const slot = page.locator(".fgf-picked");
	assert.equal(await slot.getAttribute("data-fade"), "end");
	await slot.evaluate((element) => { element.scrollLeft = element.scrollWidth; });
	await page.waitForFunction(() => document.querySelector(".fgf-picked").dataset.fade === "start");
	await slot.evaluate((element) => { element.scrollLeft = 20; });
	await page.waitForFunction(() => document.querySelector(".fgf-picked").dataset.fade === "both");
	await page.locator(".fgf-chip").nth(2).click();
	await page.locator(".fgf-chip").nth(1).click();
	await page.waitForFunction(() => document.querySelectorAll(".fgf-chip").length === 1);
	assert.equal(await slot.getAttribute("data-fade"), "none");
	await page.context().close();
});

await check("the filter column stays on screen and scrolls by itself while the page scrolls", async () => {
	const page = await open({ height: 220, cardHeight: 260 });
	await page.waitForSelector(".finished-good-filter .fgf-toggle");
	await openSpiritTreadmills(page);
	const filters = page.locator("#product-filters");
	await page.waitForSelector("#products-grid-area .item-card");
	await page.evaluate(() => window.scrollTo(0, 500));
	assert.equal(await page.evaluate(() => window.scrollY), 500);
	const stuck = await box(filters);
	assert.ok(stuck.y >= 0 && stuck.y < 40, `the filter column is ${stuck.y}px from the top of the screen`);
	assert.ok(stuck.y + stuck.height <= 220, "the filter column fits the screen");
	const room = await filters.evaluate((element) => element.scrollHeight - element.clientHeight);
	assert.ok(room > 0, "the filter column has more in it than it shows");
	// The wheel over the column scrolls the column; at its end it does not carry on to the page.
	await page.evaluate(() => window.scrollTo(0, 0));
	await page.mouse.move(stuck.x + 20, 200);
	await page.mouse.wheel(0, 3000);
	await page.waitForTimeout(200);
	await page.mouse.wheel(0, 3000);
	await page.waitForTimeout(300);
	assert.equal(await filters.evaluate((element) => Math.round(element.scrollTop)), room);
	assert.equal(await page.evaluate(() => window.scrollY), 0, "the page did not scroll with the column");
	await page.context().close();
});

await check("on a phone the filter is the panel above the list and scrolls away with the page", async () => {
	const page = await open({ width: 390, height: 700, cardHeight: 260 });
	await page.waitForSelector(".fgf-open");
	await page.locator(".fgf-open").click();
	await page.waitForSelector("#products-grid-area .item-card");
	await page.evaluate(() => window.scrollTo(0, 300));
	assert.ok((await box(page.locator("#product-filters"))).y < 0, "the panel moved up with the page");
	await page.context().close();
});

await check("removing the chip lists all the parts again", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ finished_good: ["F63"] })) });
	await page.waitForSelector(".fgf-chip");
	await page.locator(".fgf-chip").click();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 30);
	assert.equal(await count(page), "30 parts");
	await page.context().close();
});

await check("30 parts of a page of 24: the list loads the last 6 as well, and a link names the page after the first", async () => {
	const page = await open();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 30);
	assert.equal(await count(page), "30 parts");
	assert.equal(await page.locator('.shop-grid-pages a[rel="next"]').getAttribute("href"), "/all-products?start=24");
	assert.equal(await page.locator(".shop-grid-pages a[rel=prev]").count(), 0);
	assert.equal(await page.locator(".product-paging-area").count(), 0);
	await page.context().close();
});

await check("an address with start=24 lists the parts from there, with real links to the page before", async () => {
	const page = await open({ path: "/all-products?start=24" });
	await page.waitForSelector("#products-grid-area .item-card");
	assert.equal(await page.locator("#products-grid-area .item-card").count(), 6);
	assert.equal(await page.locator("#products-grid-area .item-card a").first().getAttribute("href"), "/p-25");
	assert.equal(await count(page), "30 parts");
	assert.equal(await page.locator(".shop-grid-previous").getAttribute("href"), "/all-products");
	assert.equal(await page.locator('.shop-grid-pages a[rel="prev"]').getAttribute("href"), "/all-products");
	assert.equal(await page.locator('.shop-grid-pages a[rel="next"]').count(), 0);
	await page.context().close();
});

await check("the find box looks across every group of the tree", async () => {
	const page = await open();
	await page.waitForSelector(".fgf-find");
	await page.fill(".fgf-find", "385");
	await page.waitForSelector(".fgf-found .fgf-box");
	assert.deepEqual(await page.locator(".fgf-found .fgf-box").evaluateAll((boxes) => boxes.map((box) => box.value)), ["XT"]);
	assert.match(await page.locator(".fgf-found .fgf-path").innerText(), /Spirit > Treadmills/);
	await page.context().close();
});

await check("a phone gets a button that opens the filter", async () => {
	const page = await open({ width: 390 });
	await page.waitForSelector(".fgf-open");
	assert.equal(await page.locator("#product-filters").isVisible(), false);
	await page.locator(".fgf-open").click();
	assert.equal(await page.locator("#product-filters").isVisible(), true);
	assert.equal(await page.locator(".fgf-open").getAttribute("aria-expanded"), "true");
	await page.context().close();
});

await check("a part's page says how many finished goods it fits and links each", async () => {
	const page = await open({ kind: "part", path: "/p-04" });
	await page.waitForSelector(".fgf-fits");
	assert.equal(await page.locator(".fgf-fits summary").innerText(), "Fits 2 finished goods");
	const hrefs = await page.locator(".fgf-fits li > a:not(.fgf-drawing)").evaluateAll((links) => links.map((link) => link.getAttribute("href")));
	assert.deepEqual(
		hrefs.map((href) => JSON.parse(new URL(href, "http://shop.test").searchParams.get("field_filters"))),
		[{ finished_good: ["F63"] }, { finished_good: ["F80"] }],
	);
	await page.context().close();
});

// Records the row's scroll position from the moment it is drawn: the hint shows as a move away from 0 and back.
const watchScroll = (page) =>
	page.evaluate(() => {
		window.__scrolled = [];
		window.__times = [];
		new MutationObserver(() => {
			const track = document.querySelector(".dc-track");
			if (track && !track.__watched) {
				track.__watched = true;
				track.addEventListener("scroll", () => {
					window.__scrolled.push(track.scrollLeft);
					window.__times.push(performance.now());
				});
			}
		}).observe(document.body, { childList: true, subtree: true });
	});

await check("one finished good with a drawing: one card above the list, a link to its drawing page", async () => {
	const page = await open({ path: picking("F63") });
	await page.waitForSelector(".drawing-cards .dc-card");
	assert.equal(await page.locator(".dc-card").count(), 1);
	assert.equal(await page.locator(".dc-card").getAttribute("href"), "/parts-diagram/F63");
	assert.match(await page.locator(".dc-card").innerText(), /parts diagram[\s\S]*F63[\s\S]*Open the drawing/i);
	assert.equal(await page.locator(".dc-controls").count(), 0);
	// The card sits above the grid, under the search bar.
	assert.equal(await page.evaluate(() => document.querySelector(".toolbar").nextElementSibling.classList.contains("drawing-cards")), true);
	await page.context().close();
});

await check("a finished good with no drawing has no card", async () => {
	const page = await open({ path: picking("E25") });
	await page.waitForSelector("#products-grid-area .item-card");
	await page.waitForTimeout(300);
	assert.equal(await page.locator(".drawing-cards .dc-card").count(), 0);
	assert.equal(await page.locator(".drawing-cards").isVisible(), false);
	await page.context().close();
});

await check("a second finished good with a drawing turns the card into a carousel, which scrolls half a card left, stops, and comes back once", async () => {
	const page = await open({ path: picking("F63") });
	await page.waitForSelector(".dc-card");
	await watchScroll(page);
	await page.locator('.fgf-group[data-value="Sole"] > .fgf-toggle').click();
	await page.locator('.fgf-group[data-value="Treadmills"] > .fgf-toggle').click();
	await page.locator('.fgf-box[value="F80"]').check();
	await page.waitForFunction(() => document.querySelectorAll(".dc-card").length === 2);
	await page.waitForFunction(() => sessionStorage.getItem("hub_erp_drawing_carousel_shown") === "1");
	await page.waitForTimeout(1500);
	const { scrolled, times } = await page.evaluate(() => ({ scrolled: window.__scrolled, times: window.__times }));
	const width = await page.locator(".dc-card").first().evaluate((card) => card.offsetWidth);
	const furthest = Math.max(...scrolled);
	assert.ok(furthest > width * 0.4 && furthest <= width * 0.5 + 1, `the row went ${furthest}px, a card is ${width}px`);
	// Out in about 450 ms, and back to the start about 1200 ms after it began.
	const reached = times[scrolled.indexOf(furthest)] - times[0];
	const total = times.at(-1) - times[0];
	assert.ok(reached > 300 && reached < 600, `the row reached the far point after ${reached} ms`);
	assert.ok(total > 1000 && total < 1400, `the hint took ${total} ms`);
	assert.equal(await page.locator(".dc-track").evaluate((track) => track.scrollLeft), 0);
	assert.equal(await page.locator(".dc-dot").count(), 2);
	assert.equal(await page.locator(".dc-prev").isDisabled(), true);
	// Next shows the second card.
	await page.locator(".dc-next").click();
	await page.waitForFunction(() => document.querySelector(".dc-next").disabled);
	assert.equal(await page.locator('.dc-dot[aria-current="true"]').getAttribute("data-index"), "1");
	await page.context().close();
});

await check("the hint plays once a visit: a carousel drawn again does not scroll", async () => {
	const page = await open({ path: picking("F63", "F80") });
	await page.waitForFunction(() => sessionStorage.getItem("hub_erp_drawing_carousel_shown") === "1");
	await page.reload();
	await watchScroll(page);
	await page.waitForFunction(() => document.querySelectorAll(".dc-card").length === 2);
	await page.waitForTimeout(1500);
	assert.deepEqual(await page.evaluate(() => window.__scrolled), []);
	await page.context().close();
});

await check("with reduced motion the carousel does not scroll by itself", async () => {
	const page = await open({ path: picking("F63", "F80"), reducedMotion: "reduce" });
	await watchScroll(page);
	await page.waitForFunction(() => document.querySelectorAll(".dc-card").length === 2);
	await page.waitForTimeout(1500);
	assert.deepEqual(await page.evaluate(() => window.__scrolled), []);
	assert.equal(await page.locator(".dc-dot").count(), 2);
	await page.context().close();
});

await check("a part's page links the finished good whose drawing shows it, at its callout", async () => {
	const page = await open({ kind: "part", path: "/p-04" });
	await page.waitForSelector(".fgf-fits .fgf-drawing", { state: "attached" });
	assert.equal(await page.locator(".fgf-drawing").count(), 1);
	assert.equal(await page.locator('li[data-finished-good="F63"] .fgf-drawing').textContent(), "See it on the drawing (37)");
	assert.equal(await page.locator(".fgf-drawing").getAttribute("href"), "/parts-diagram/F63?drawing=F63-YT101#37");
	await page.context().close();
});

// --- The scrolling list --------------------------------------------------------------------------------------------

const scrollToEnd = async (page, times = 1) => {
	for (let n = 0; n < times; n++) {
		await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
		await page.waitForTimeout(300);
	}
};
// The first card whose top is on screen, by its link.
const firstOnScreen = (page) =>
	page.evaluate(() => {
		const card = [...document.querySelectorAll("#products-grid-area .item-card")].find((one) => one.getBoundingClientRect().top >= 0);
		return card?.querySelector("a").getAttribute("href");
	});
// How far below the top of the screen that card is.
const topOf = (page, href) => page.evaluate((link) => document.querySelector(`#products-grid-area a[href="${link}"]`).closest(".item-card").getBoundingClientRect().top, href);
const startOf = (page) => new URL(page.url()).searchParams.get("start");

await check("300 parts: the count is on top and only the cards near the screen are drawn", async () => {
	const page = await open({ size: 300, height: 900, cardHeight: 300 });
	await page.waitForSelector("#products-grid-area .item-card");
	assert.equal(await count(page), "300 parts");
	const drawn = await gridCards(page);
	assert.ok(drawn >= 3 && drawn <= 30, `${drawn} cards are drawn`);
	await page.context().close();
});

await check("scrolling loads the next pages, draws only the cards near the screen, and the address follows without a new history entry", async () => {
	const page = await open({ size: 300, height: 900, cardHeight: 300 });
	await page.waitForSelector("#products-grid-area .item-card");
	assert.equal(startOf(page), null);
	const history = await page.evaluate(() => window.history.length);
	await scrollToEnd(page, 6);
	const start = Number(startOf(page));
	assert.ok(start >= 24 && start % 24 === 0, `the address says start=${start}`);
	assert.equal(await page.evaluate(() => window.history.length), history);
	assert.ok((await gridCards(page)) <= 30, "only the cards near the screen are drawn");
	// The count stays on top while the page scrolls.
	const bar = await box(page.locator(".shop-grid-count"));
	assert.ok(bar.y >= -1 && bar.y < 2, `the count is ${bar.y}px from the top`);
	assert.equal(await count(page), "300 parts");
	await page.context().close();
});

await check("coming back from a part with Back puts the list at the same place, with the same address", async () => {
	const page = await open({ size: 300, height: 900, cardHeight: 300 });
	await page.waitForSelector("#products-grid-area .item-card");
	await scrollToEnd(page, 5);
	await page.evaluate(() => window.scrollBy(0, -700));
	await page.waitForTimeout(300);
	const card = await firstOnScreen(page);
	const where = { address: page.url(), card, top: await topOf(page, card) };
	assert.notEqual(startOf(page), null);
	await Promise.all([page.waitForURL(/\/m-\d+$/), page.locator(`a[href="${where.card}"]`).first().click()]);
	await page.goBack();
	await page.waitForSelector("#products-grid-area .item-card");
	await page.waitForTimeout(500);
	assert.equal(page.url(), where.address);
	// The same part is at the top of the screen, as far down as it was: not the same pixels, since the rows the visitor scrolled past
	// without drawing had only a guessed height before.
	assert.equal(await firstOnScreen(page), where.card);
	assert.ok(Math.abs((await topOf(page, where.card)) - where.top) <= 3, "the part is where it was on the screen");
	assert.equal(await count(page), "300 parts");
	await page.context().close();
});

await check("a refused call for the next page ends in \"Could not load more parts\" and Try again asks once more", async () => {
	// A tall screen draws the row at the end of the list, where the message is, without a scroll (a scroll asks again by itself).
	const page = await open({ size: 300, height: 2400, cardHeight: 300, failOnce: true });
	await page.waitForSelector(".shop-grid-failed");
	assert.match(await page.locator(".shop-grid-failed").innerText(), /Could not load more parts/);
	assert.equal(await page.locator('a[href="/m-025"]').count(), 0);
	await page.locator(".shop-grid-failed button").click();
	await page.waitForSelector('a[href="/m-025"]', { state: "attached" });
	assert.equal(await page.locator(".shop-grid-failed").count(), 0);
	await page.context().close();
});

await check("the list view is the same list, one part a row, and the grid comes back", async () => {
	const page = await open({ height: 6000 });
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 30);
	await page.locator("#list").click();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .list-row").length === 30);
	assert.equal(await page.locator("#products-grid-area .item-card").count(), 0);
	assert.equal(await page.locator("#products-grid-area").isVisible(), true);
	assert.equal(await page.evaluate(() => localStorage.getItem("product_view")), "List View");
	assert.equal(await count(page), "30 parts");
	await page.locator("#image-view").click();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 30);
	assert.equal(await page.locator("#products-grid-area .list-row").count(), 0);
	await page.context().close();
});

await check("a phone draws two cards a row", async () => {
	const page = await open({ width: 390, size: 300, height: 700, cardHeight: 200 });
	await page.waitForSelector("#products-grid-area .item-card");
	assert.equal(await page.locator('.shop-grid-row[data-index="0"] .item-card').count(), 2);
	await page.context().close();
});

await check("a machine with no part says so and offers the way out: Remove this machine lists all the parts", async () => {
	const page = await open({ path: picking("LB") });
	await page.waitForSelector(".shop-no-parts");
	assert.equal(await page.locator(".shop-no-parts h3").innerText(), "No parts fit Treadmill Recumbent Spirit 7.0R Blk");
	assert.deepEqual(await page.locator(".shop-no-parts button").allInnerTexts(), ["Remove this machine", "Search all parts"]);
	await page.locator(".shop-no-parts-machine").click();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 30);
	assert.equal(await page.locator(".fgf-chip").count(), 0);
	assert.equal(await page.locator(".shop-no-parts").count(), 0);
	await page.context().close();
});

await check("no part fits the machine and the search: Search all parts drops both", async () => {
	const page = await open({ path: picking("LB") + "&search=belt" });
	await page.waitForSelector(".shop-no-parts");
	assert.equal(await page.locator(".shop-no-parts h3").innerText(), "No parts fit Treadmill Recumbent Spirit 7.0R Blk and match \u201cbelt\u201d");
	await page.locator(".shop-no-parts-all").click();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 30);
	assert.equal(await page.inputValue("#search-box"), "");
	assert.equal(await page.locator(".fgf-chip").count(), 0);
	assert.equal(new URL(page.url()).searchParams.get("search"), null);
	await page.context().close();
});

await check("a search that fits no part, with no machine picked, says so", async () => {
	const page = await open({ path: "/all-products?search=zzz" });
	await page.waitForSelector(".shop-no-parts");
	assert.equal(await page.locator(".shop-no-parts h3").innerText(), "No parts match \u201czzz\u201d");
	assert.deepEqual(await page.locator(".shop-no-parts button").allInnerTexts(), ["Search all parts"]);
	await page.context().close();
});

await check("with no finished good filter named, the page is Webshop's own", async () => {
	const page = await open({ enabled: false });
	await page.waitForSelector("#products-grid-area .item-card");
	assert.equal(await gridCards(page), 24);
	assert.equal(await page.locator(".finished-good-filter, .fgf-open, .drawing-cards").count(), 0);
	assert.equal(await paging(page), "");
	await page.context().close();
});

await check("with no finished good filter named, the search box opens Webshop's drop-down and leaves the list alone", async () => {
	const page = await open({ enabled: false });
	await page.waitForSelector("#products-grid-area .item-card");
	await page.fill("#search-box", "belt");
	await page.waitForSelector("#search-results-container:not(.hidden) #product-scroll .dropdown-item");
	assert.deepEqual(await page.locator("#product-scroll .dropdown-item a").allInnerTexts(), ["Belt", "Belt, long"]);
	await page.waitForTimeout(500);
	assert.equal(await gridCards(page), 24);
	assert.equal(new URL(page.url()).searchParams.get("search"), null);
	await page.context().close();
});

await check("with no finished good filter named, Next is Webshop's own paging, with no count", async () => {
	const page = await open({ enabled: false });
	await page.waitForSelector(".btn-next:not([disabled])");
	await Promise.all([page.waitForURL(/start=24/), page.locator(".btn-next").click()]);
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 6);
	assert.equal(await page.locator(".btn-prev").isDisabled(), false);
	assert.equal(await paging(page), "");
	await page.context().close();
});

await browser.close();
if (failed) {
	console.error(`${failed} check(s) failed. If Webshop changed, read its product_ui/views.js against shop_finished_good_filter.js.`);
	process.exit(1);
}
