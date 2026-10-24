// License: MIT
// A headless-browser check of the shop's machine filter (public/js/shop_machine_filter.js) against Webshop's own
// product list script.
//
// The filter changes four methods of Webshop's `ProductView`, one class (`ProductSearch`) and `frappe.call`. Webshop's
// `version-16` branch has no tags, so an update can change any of them without a notice. This check loads Webshop's
// real `views.js`, `grid.js`, `list.js`, `search.js` and `all-products/index.js` from a checkout, then the filter's
// script, in one page, with a stand-in for the server. It ticks a machine and counts the cards. It also checks the
// drawing cards above the list (shop_drawing_cards.js): one card, the carousel and its one-time hint, and the
// "See it on the drawing" link on a part's page.
//
//   git clone --depth 1 --branch version-16 https://github.com/frappe/webshop /tmp/webshop
//   WEBSHOP_DIR=/tmp/webshop npm run check:shop
//
// Chrome is the browser: Google Chrome on the PATH's usual places, or CHROME_PATH.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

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

// --- What the server would answer --------------------------------------------------------------------------------

const PAGE = 24;
const PARTS = Array.from({ length: 30 }, (_, n) => `P-${String(n + 1).padStart(2, "0")}`);
// code: [name, brand, type, parts]
const MACHINES = {
	F63: ["F63", "Sole", "Treadmills", PARTS.slice(0, 5)],
	F80: ["F80", "Sole", "Treadmills", PARTS.slice(3, 8)],
	E25: ["E25", "Sole", "Ellipticals", PARTS.slice(10, 12)],
	XT: ["XT385", "Spirit", "Treadmills", PARTS.slice(20, 23)],
};
// The machines with a drawing in the shop: code -> drawing title. E25 and XT have none.
const DRAWINGS = { F63: "F63-YT101", F80: "F80-YT201" };
const NAMES = Object.fromEntries(PARTS.map((code, n) => [code, n === 0 ? "Belt" : n === 3 ? "Belt, long" : `Part ${n + 1}`]));

function machineRow([name, brand, type], code) {
	return { value: code, label: name, group: `${brand} > ${type}` };
}

function nodes({ path, query, start }, enabled) {
	if (!enabled) return { enabled: false };
	const levels = ["brand", "item_group"];
	const rows = Object.entries(MACHINES).filter(([code, [name, brand, type]]) => {
		const [b, t] = JSON.parse(path || "[]");
		if (query) return `${code} ${name}`.toLowerCase().includes(query.toLowerCase());
		return (!b || b === brand) && (!t || t === type);
	});
	const answer = { enabled: true, label: "Find parts for your machine", levels };
	const depth = JSON.parse(path || "[]").length;
	if (!query && depth < 2) {
		const key = depth === 0 ? 1 : 2;
		const counts = {};
		for (const [, machine] of rows) counts[machine[key]] = (counts[machine[key]] || 0) + 1;
		return { ...answer, kind: "groups", nodes: Object.entries(counts).map(([value, count]) => ({ value, count })), has_more: false };
	}
	return {
		...answer,
		kind: "machines",
		nodes: rows.slice(Number(start) || 0, (Number(start) || 0) + 50).map(([code, machine]) => machineRow(machine, code)),
		has_more: false,
	};
}

// Without a machine filter, search.py adds no `total_count` and reads no `machine` key: the answer is Webshop's own.
function listing(args, enabled) {
	const filters = args.query_args.field_filters || {};
	let codes = PARTS;
	if (enabled && filters.machine?.length) {
		codes = PARTS.filter((code) => filters.machine.some((machine) => MACHINES[machine][3].includes(code)));
	}
	const term = (args.query_args.search || "").toLowerCase();
	if (term) codes = codes.filter((code) => `${code} ${NAMES[code]}`.toLowerCase().includes(term));
	const start = args.query_args.from_filters ? 0 : Number(args.query_args.start) || 0;
	const page = codes.slice(start, start + PAGE);
	const result = {
		items: page.map((code) => ({ item_code: code, web_item_name: NAMES[code], route: code.toLowerCase() })),
		filters: {},
		settings: { products_per_page: PAGE },
		items_count: codes.length - start,
		discounts: [],
	};
	return enabled ? { ...result, total_count: codes.length } : result;
}

function server(method, args, enabled) {
	if (method.endsWith("get_machine_nodes")) return nodes(args, enabled);
	if (method.endsWith("get_machine_names")) {
		return JSON.parse(args.codes).map((code) => ({ value: code, label: MACHINES[code][0] }));
	}
	if (method.endsWith("get_product_filter_data")) return listing(args, enabled);
	if (method === "webshop.templates.pages.product_search.search") {
		const term = args.query.toLowerCase();
		const hits = PARTS.filter((code) => `${code} ${NAMES[code]}`.toLowerCase().includes(term)).slice(0, 10);
		return { product_results: hits.map((code) => ({ item_code: code, web_item_name: NAMES[code], route: code.toLowerCase() })), category_results: [] };
	}
	if (method.endsWith("get_machines_for_part")) {
		const rows = Object.entries(MACHINES).filter(([, machine]) => machine[3].includes(args.item_code));
		return { total: rows.length, nodes: rows.map(([code, machine]) => machineRow(machine, code)), has_more: false };
	}
	if (method.endsWith("shop_drawings")) {
		return JSON.parse(args.machines)
			.filter((code) => DRAWINGS[code])
			.map((code) => ({ machine: code, machine_name: MACHINES[code][0], title: DRAWINGS[code], image: "", url: `/parts-diagram/${code}` }));
	}
	if (method.endsWith("shop_drawings_for_part")) {
		// P-04 is callout 37 on F63's drawing; F80's drawing does not show it.
		return args.item_code === "P-04" ? { F63: { title: DRAWINGS.F63, callouts: ["37"], url: "/parts-diagram/F63?drawing=F63-YT101#37" } } : {};
	}
	throw new Error(`Unexpected call ${method}`);
}

// --- The page: Webshop's markup, Frappe's globals as stand-ins, Webshop's scripts, then the filter ------------------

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
	window.webshop = { webshop: { shopping_cart: { bind_add_to_cart_action() {} }, wishlist: { bind_wishlist_action() {} } } };
`;

function pageHtml(kind) {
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
		...["views.js", "grid.js", "list.js", "search.js"].map(webshopJs),
		read(app, "hub_erp/public/js/shop_drawing_cards.js"),
		read(app, "hub_erp/public/js/shop_machine_filter.js"),
		kind === "part" ? "" : read(webshopDir, "webshop/www/all-products/index.js"),
	];
	const css = "@media (max-width: 767.98px) { .d-md-block, #product-filters { display: none; } #product-filters.show { display: block; } } .d-md-none { display: none; } @media (max-width: 767.98px) { .d-md-none { display: block; } }";
	return `<!doctype html><html><head><style>${read(app, "hub_erp/public/css/shop_machine_filter.css")}${css}</style></head><body>${body}${scripts
		.map((code) => `<script>${code.replaceAll("</script>", "<\\/script>")}</script>`)
		.join("")}</body></html>`;
}

// --- The checks --------------------------------------------------------------------------------------------------

const browser = await chromium.launch(
	process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" },
);
let failed = 0;
const pageErrors = [];

async function open({ enabled = true, kind = "list", width = 1280, path = "/all-products", reducedMotion = "no-preference" } = {}) {
	const context = await browser.newContext({ viewport: { width, height: 900 }, reducedMotion });
	const page = await context.newPage();
	page.on("pageerror", (error) => pageErrors.push(error.message));
	await page.exposeFunction("__serverCall", (method, args) => server(method, args, enabled));
	await page.route("http://shop.test/**", (route) =>
		route.fulfill({ contentType: "text/html", body: pageHtml(kind) }),
	);
	await page.goto(`http://shop.test${path}`);
	return page;
}

// Webshop draws both views and hides one; count the grid's.
const gridCards = (page) => page.locator("#products-grid-area .item-card").count();
const paging = (page) => page.locator(".product-paging-area .col-3").innerText();

async function check(name, run) {
	try {
		pageErrors.length = 0;
		await run();
		assert.deepEqual(pageErrors, [], "the page raised an error");
		console.log(`ok   ${name}`);
	} catch (error) {
		failed += 1;
		console.log(`FAIL ${name}\n     ${error.message.split("\n").join("\n     ")}`);
	}
}

await check("nothing ticked: the first page of all the parts, with the count", async () => {
	const page = await open();
	await page.waitForSelector("#products-grid-area .item-card");
	assert.equal(await gridCards(page), 24);
	assert.equal(await paging(page), "1-24 of 30 parts");
	await page.context().close();
});

await check("brand, type, machine: ticking F63 lists its 5 parts", async () => {
	const page = await open();
	await page.waitForSelector(".machine-filter .mf-toggle");
	assert.deepEqual(await page.locator(".mf-tree > .mf-group .mf-name").allInnerTexts(), ["Sole", "Spirit"]);
	await page.locator('.mf-group[data-value="Sole"] > .mf-toggle').click();
	await page.waitForSelector('.mf-group[data-value="Treadmills"]');
	await page.locator('.mf-group[data-value="Treadmills"] > .mf-toggle').click();
	await page.locator('.mf-box[value="F63"]').check();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 5);
	assert.equal(await paging(page), "1-5 of 5 parts");
	assert.deepEqual(JSON.parse(new URL(page.url()).searchParams.get("field_filters")), { machine: ["F63"] });
	assert.equal(await page.locator(".mf-chip").count(), 1);
	await page.context().close();
});

await check("a second machine adds its parts; P-04 and P-05 are on both and show once", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ machine: ["F63"] })) });
	await page.waitForSelector(".mf-chip");
	assert.equal(await page.locator(".mf-chip").innerText(), "F63 ×");
	await page.locator('.mf-group[data-value="Sole"] > .mf-toggle').click();
	await page.locator('.mf-group[data-value="Treadmills"] > .mf-toggle').click();
	await page.locator('.mf-box[value="F80"]').check();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 8);
	assert.equal(await paging(page), "1-8 of 8 parts");
	await page.context().close();
});

await check("the search box searches inside the pick only", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ machine: ["F63"] })) });
	await page.waitForSelector("#products-grid-area .item-card");
	await page.fill("#search-box", "belt");
	// P-01 "Belt" and P-04 "Belt, long" are on F63; no other part is named Belt.
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 2);
	assert.equal(await paging(page), "1-2 of 2 parts");
	assert.equal(new URL(page.url()).searchParams.get("search"), "belt");
	assert.equal(await page.inputValue("#search-box"), "belt");
	await page.context().close();
});

await check("a search that matches nothing in the pick shows no count, and clearing it shows the pick again", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ machine: ["F63"] })) });
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 5);
	await page.fill("#search-box", "zzz");
	await page.waitForFunction(() => new URL(location.href).searchParams.get("search") === "zzz");
	await page.waitForSelector(".cart-empty-message");
	assert.match(await page.locator(".cart-empty-message").innerText(), /No products found/);
	assert.equal(await paging(page), "");
	assert.equal(await page.locator(".btn-next").isDisabled(), true);
	await page.fill("#search-box", "");
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 5);
	assert.equal(await paging(page), "1-5 of 5 parts");
	await page.context().close();
});

await check("removing the chip lists all the parts again", async () => {
	const page = await open({ path: "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ machine: ["F63"] })) });
	await page.waitForSelector(".mf-chip");
	await page.locator(".mf-chip").click();
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 24);
	assert.equal(await paging(page), "1-24 of 30 parts");
	await page.context().close();
});

await check("paging: Next shows the last 6 of 30 parts", async () => {
	const page = await open();
	await page.waitForSelector(".btn-next:not([disabled])");
	await Promise.all([page.waitForURL(/start=24/), page.locator(".btn-next").click()]);
	await page.waitForFunction(() => document.querySelectorAll("#products-grid-area .item-card").length === 6);
	assert.equal(await paging(page), "25-30 of 30 parts");
	await page.context().close();
});

await check("the find box looks across every brand and type", async () => {
	const page = await open();
	await page.waitForSelector(".mf-find");
	await page.fill(".mf-find", "385");
	await page.waitForSelector(".mf-found .mf-box");
	assert.deepEqual(await page.locator(".mf-found .mf-box").evaluateAll((boxes) => boxes.map((box) => box.value)), ["XT"]);
	assert.match(await page.locator(".mf-found .mf-path").innerText(), /Spirit > Treadmills/);
	await page.context().close();
});

await check("a phone gets a button that opens the filter", async () => {
	const page = await open({ width: 390 });
	await page.waitForSelector(".mf-open");
	assert.equal(await page.locator("#product-filters").isVisible(), false);
	await page.locator(".mf-open").click();
	assert.equal(await page.locator("#product-filters").isVisible(), true);
	assert.equal(await page.locator(".mf-open").getAttribute("aria-expanded"), "true");
	await page.context().close();
});

await check("a part's page says how many machines it fits and links each", async () => {
	const page = await open({ kind: "part", path: "/p-04" });
	await page.waitForSelector(".mf-fits");
	assert.equal(await page.locator(".mf-fits summary").innerText(), "Fits 2 machines");
	const hrefs = await page.locator(".mf-fits li > a:not(.mf-drawing)").evaluateAll((links) => links.map((link) => link.getAttribute("href")));
	assert.deepEqual(
		hrefs.map((href) => JSON.parse(new URL(href, "http://shop.test").searchParams.get("field_filters"))),
		[{ machine: ["F63"] }, { machine: ["F80"] }],
	);
	await page.context().close();
});

const picking = (...codes) => "/all-products?field_filters=" + encodeURIComponent(JSON.stringify({ machine: codes }));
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

await check("one machine with a drawing: one card above the list, a link to its drawing page", async () => {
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

await check("a machine with no drawing has no card", async () => {
	const page = await open({ path: picking("E25") });
	await page.waitForSelector("#products-grid-area .item-card");
	await page.waitForTimeout(300);
	assert.equal(await page.locator(".drawing-cards .dc-card").count(), 0);
	assert.equal(await page.locator(".drawing-cards").isVisible(), false);
	await page.context().close();
});

await check("a second machine with a drawing turns the card into a carousel, which scrolls half a card left, stops, and comes back once", async () => {
	const page = await open({ path: picking("F63") });
	await page.waitForSelector(".dc-card");
	await watchScroll(page);
	await page.locator('.mf-group[data-value="Sole"] > .mf-toggle').click();
	await page.locator('.mf-group[data-value="Treadmills"] > .mf-toggle').click();
	await page.locator('.mf-box[value="F80"]').check();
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

await check("a part's page links the machine whose drawing shows it, at its callout", async () => {
	const page = await open({ kind: "part", path: "/p-04" });
	await page.waitForSelector(".mf-fits .mf-drawing", { state: "attached" });
	assert.equal(await page.locator(".mf-drawing").count(), 1);
	assert.equal(await page.locator('li[data-machine="F63"] .mf-drawing').textContent(), "See it on the drawing (37)");
	assert.equal(await page.locator(".mf-drawing").getAttribute("href"), "/parts-diagram/F63?drawing=F63-YT101#37");
	await page.context().close();
});

await check("with no machine filter named, the page is Webshop's own", async () => {
	const page = await open({ enabled: false });
	await page.waitForSelector("#products-grid-area .item-card");
	assert.equal(await gridCards(page), 24);
	assert.equal(await page.locator(".machine-filter, .mf-open, .drawing-cards").count(), 0);
	assert.equal(await paging(page), "");
	await page.context().close();
});

await check("with no machine filter named, the search box opens Webshop's drop-down and leaves the list alone", async () => {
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

await check("with no machine filter named, Next is Webshop's own paging, with no count", async () => {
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
	console.error(`${failed} check(s) failed. If Webshop changed, read its product_ui/views.js against shop_machine_filter.js.`);
	process.exit(1);
}
