// License: MIT
// A headless-browser check of the Desk's Ask AI side panel (public/js/ask_ai.js, public/css/ask_ai.css) with the built chat
// (frontend/src/pages/ask_ai/, built to public/frontend/ask_ai/ask_ai.js). See docs/erp-app/ask-ai/index.md.
//
// The page is a stand-in for one Desk page: the framework's own Desk stylesheet (desk.bundle.css, from DESK_CSS) and the Desk's
// layout around a page (the sidebar and `.main-section`, as www/desk.html and the sidebar draw them), a page head with the
// framework's top bar, the framework's read-only `Array.prototype.move` and `Object.prototype.setDefault` (frappe/utils/utils.js),
// the framework's design tokens with stand-in values (light and dark), and, for a theme, Hub Core's real Desk theme
// (public/css/hub_desk_theme.css) with the accent inputs set as branding/theme.py does. The checks open the panel, measure the page
// beside it, read the chat's colors inside its shadow root and compare them with the tokens, send a message, and count every
// request the page makes.
//
// DESK_CSS is the framework's built Desk stylesheet, of the version the ERP image pins. From the ERP's starter image:
//
//   docker run --rm --entrypoint sh <erp-image> -c 'cat apps/frappe/frappe/public/dist/css/desk.bundle.*.css' > /tmp/desk.bundle.css
//   npm --prefix frontend run build -- ask_ai
//   DESK_CSS=/tmp/desk.bundle.css npm run check:ask-ai
//
// Chrome is the browser: Google Chrome on the PATH's usual places, or CHROME_PATH.

import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url));
const app = resolve(here, "..");
const read = (path) => readFileSync(join(app, path), "utf8");
const CHAT = "hub_erp/public/frontend/ask_ai/ask_ai.js";
if (!existsSync(join(app, CHAT))) {
	console.error("Build the chat first: npm --prefix frontend run build -- ask_ai");
	process.exit(1);
}

const DESK_CSS = process.env.DESK_CSS;
if (!DESK_CSS || !existsSync(DESK_CSS)) {
	console.error("Set DESK_CSS to the framework's built desk.bundle.css (see the head of this file).");
	process.exit(1);
}
const deskCss = readFileSync(DESK_CSS, "utf8");

const jquery = readFileSync(createRequire(import.meta.url).resolve("jquery/dist/jquery.min.js"), "utf8");
const ORIGIN = "http://desk.test";
// The theme inputs branding/theme.py sets for Accent iris (Radix's published step 9 and its text), light and dark.
const THEME_INPUTS = ":root, [data-theme=\"light\"], [data-theme=\"dark\"] { --hub-accent-9: #5b5bd6; --hub-accent-contrast: #ffffff; }";

// Stand-ins for the framework's tokens: the values do not matter, only that the chat shows these and no others. Dark is set on
// <html data-theme="dark">, as the framework does.
const TOKENS = `
:root, [data-theme="light"] {
	--surface-base: rgb(255, 255, 254); --radius-md: 8px;
	--fg-color: rgb(255, 255, 254); --card-bg: rgb(255, 255, 253); --popover-bg: rgb(255, 255, 252);
	--text-color: rgb(20, 21, 22); --text-muted: rgb(90, 91, 92); --heading-color: rgb(10, 11, 12);
	--border-color: rgb(220, 221, 222); --control-bg: rgb(240, 241, 242); --subtle-fg: rgb(244, 245, 246);
	--fg-hover-color: rgb(236, 237, 238); --outline-gray-3: rgb(160, 161, 162); --btn-primary: rgb(30, 31, 32);
	--neutral: rgb(255, 255, 255); --red-500: rgb(220, 40, 40); --border-radius-md: 8px;
	--font-stack: "Hub Test Sans", Georgia, serif; --text-sm: 13px; --margin-xs: 4px; --padding-sm: 8px; --padding-md: 16px;
}
[data-theme="dark"] {
	--surface-base: rgb(25, 26, 27);
	--fg-color: rgb(25, 26, 27); --card-bg: rgb(25, 26, 28); --popover-bg: rgb(25, 26, 29);
	--text-color: rgb(230, 231, 232); --text-muted: rgb(160, 161, 163); --heading-color: rgb(245, 246, 247);
	--border-color: rgb(60, 61, 62); --control-bg: rgb(40, 41, 42); --subtle-fg: rgb(35, 36, 37);
	--fg-hover-color: rgb(45, 46, 47); --outline-gray-3: rgb(110, 111, 112); --btn-primary: rgb(225, 226, 227);
	--neutral: rgb(15, 16, 17);
}
body { margin: 0; font-family: var(--font-stack); color: var(--text-color); background: var(--fg-color); }
.page-content { height: 600px; background: rgb(200, 200, 200); }
/* The framework's icon size (Desk's icons.scss), for the panel's header buttons. */
.icon-sm { width: 14px; height: 14px; }
`;

// The framework's side of what ask_ai.js uses, with `frappe.require` loading a script as Desk's does.
const FRAPPE = String.raw`
Object.defineProperty(Array.prototype, "move", { value: function (from, to) { this.splice(to, 0, this.splice(from, 1)[0]); } });
Object.defineProperty(Object.prototype, "setDefault", { value: function (key, value) { if (!(key in this)) this[key] = value; return this[key]; } });
window.__ = (text, args) => (args ? text.replace(/\{(\d+)\}/g, (_, i) => args[i]) : text);
window.hub_erp = {};
// The form model's documents, by DocType and name (the framework's provide.js makes this global).
window.locals = {};
window.frappe = {
	get_route: () => ["Form", "Sales Order", "SO-0123"],
	router: { on: () => {} },
	require: (urls) => Promise.all(urls.map((url) => new Promise((done, fail) => {
		const script = document.createElement("script");
		script.src = url;
		script.onload = done;
		script.onerror = fail;
		document.head.append(script);
	}))),
	utils: { icon: (name) => '<svg class="icon icon-sm" data-icon="' + name + '"></svg>' },
	ui: { keys: { add_shortcut: (options) => { window.__shortcut = options; }, get_shortcut_label: () => "Shift+Ctrl+Space" } },
};
`;

function pageHtml({ dark, brand }) {
	const theme = brand ? `<style>${read("hub_erp/public/css/hub_desk_theme.css")}</style><style>${THEME_INPUTS}</style>` : "";
	return `<!doctype html><html data-theme="${dark ? "dark" : "light"}"><head>
<style>${deskCss}</style><style>${TOKENS}</style>${theme}<style>${read("hub_erp/public/css/ask_ai.css")}</style>
<script>${jquery}</script><script>${FRAPPE}</script><script>${read("hub_erp/public/js/ask_ai.js")}</script>
</head><body>
<div class="body-sidebar-container expanded"><div class="body-sidebar"></div></div>
<div class="main-section"><header></header><div id="body">
<div class="page-container"><div class="page-head"><div class="standard-items-section">
	<button id="small-search-button">Search</button><div class="page-actions"></div></div></div>
	<div class="page-content">Sales Order SO-0123</div></div>
</div><footer></footer></div>
<script>$(document).trigger("page-change", document.querySelector(".page-container"));</script>
</body></html>`;
}

const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" });
let failed = 0;
const pageErrors = [];

async function open({ dark = false, brand = false, width = 1280, height = 800 } = {}) {
	const context = await browser.newContext({ viewport: { width, height } });
	const page = await context.newPage();
	page.requests = [];
	page.on("pageerror", (error) => pageErrors.push(error.message));
	page.on("console", (message) => {
		if (/licen[cs]e/i.test(message.text())) pageErrors.push(`console: ${message.text()}`);
		if (process.env.DEBUG) console.log(`     [page] ${message.text()}`);
	});
	page.on("request", (request) => page.requests.push(request.url()));
	await context.route("**/*", (route) => {
		const url = new URL(route.request().url());
		if (url.origin !== ORIGIN) return route.abort();
		if (url.pathname === "/") return route.fulfill({ contentType: "text/html; charset=utf-8", body: pageHtml({ dark, brand }) });
		if (url.pathname === "/assets/hub_erp/frontend/ask_ai/ask_ai.js") return route.fulfill({ contentType: "text/javascript; charset=utf-8", body: read(CHAT) });
		return route.fulfill({ status: 404, body: "" });
	});
	await page.goto(`${ORIGIN}/`);
	return page;
}

async function openPanel(page) {
	await page.click(".hub-ask-ai-button");
	await page.waitForFunction(() => document.querySelector(".hub-ask-ai-chat-host")?.shadowRoot?.querySelector("textarea"));
}

// What a token is in the page, as the browser computes it (`rgb(...)`), read through a probe element.
function token(page, name, property = "color") {
	return page.evaluate(
		([name, property]) => {
			const probe = document.createElement("div");
			probe.style.setProperty(property, `var(${name})`);
			document.body.append(probe);
			const value = getComputedStyle(probe).getPropertyValue(property);
			probe.remove();
			return value;
		},
		[name, property],
	);
}

// The chat's own colors, after a message is typed (the send button is on): its surface, its text, the message box, the send
// button and the font, read by CopilotKit's own test names.
async function chatLook(page) {
	await page.locator(".hub-ask-ai-chat-host textarea").pressSequentially("Hi");
	await page.locator(".hub-ask-ai-chat-host [data-testid=copilot-chat-input-send]:enabled").waitFor();
	// CopilotKit's colors fade in (`transition-colors`).
	await page.waitForTimeout(400);
	return page.evaluate(() => {
		const root = document.querySelector(".hub-ask-ai-chat-host").shadowRoot;
		const style = (testid) => getComputedStyle(root.querySelector(`[data-testid=${testid}]`));
		return {
			background: style("copilot-chat-view").backgroundColor,
			text: style("copilot-chat-view").color,
			box: style("copilot-chat-input-shell").backgroundColor,
			send: style("copilot-chat-input-send").backgroundColor,
			sendText: style("copilot-chat-input-send").color,
			font: style("copilot-chat-input-textarea").fontFamily,
			bodyText: root.textContent,
		};
	});
}

async function check(name, run) {
	if (process.env.ONLY && !name.includes(process.env.ONLY)) return;
	try {
		pageErrors.length = 0;
		await run();
		assert.deepEqual(pageErrors, [], "the page raised an error or a license warning");
		console.log(`ok   ${name}`);
	} catch (error) {
		failed += 1;
		const onPage = pageErrors.length ? `\n     page errors: ${pageErrors.join("; ")}` : "";
		console.log(`FAIL ${name}\n     ${error.message.replaceAll("\n", "\n     ")}${onPage}`);
	}
}

await check("the button opens the panel, and on the Desk's own layout the page ends where the panel starts", async () => {
	const page = await open({ width: 1440, height: 900 });
	const before = await page.locator(".main-section").boundingBox();

	await openPanel(page);

	const after = await page.locator(".main-section").boundingBox();
	const panel = await page.locator(".hub-ask-ai-panel").boundingBox();
	assert.equal(panel.width, 400);
	assert.equal(panel.x + panel.width, 1440);
	assert.equal(after.x + after.width, panel.x);
	assert.equal(before.width - after.width, 400);
	assert.ok(await page.locator(".hub-ask-ai-button").isHidden(), "the Ask AI button is hidden while the panel is open");
	assert.equal(await page.locator(".hub-ask-ai-about").innerText(), "About: Sales Order SO-0123");
	assert.match((await chatLook(page)).bodyText, /Not connected yet/);
	await page.context().close();
});

await check("the chat loads with no error where the Desk has made Array.prototype.move read-only", async () => {
	const page = await open();
	await openPanel(page);
	await page.waitForTimeout(500);

	assert.equal(await page.evaluate(() => Object.getOwnPropertyDescriptor(Array.prototype, "move").writable), false);
	await page.context().close();
});

for (const { label, options } of [
	{ label: "light", options: {} },
	{ label: "dark", options: { dark: true } },
	{ label: "light, with a theme", options: { brand: true } },
	{ label: "dark, with a theme", options: { dark: true, brand: true } },
]) {
	await check(`${label}: the chat's colors and font are the Desk's tokens`, async () => {
		const page = await open(options);
		await openPanel(page);

		const look = await chatLook(page);
		assert.equal(look.background, await token(page, "--fg-color", "background-color"));
		assert.equal(look.text, await token(page, "--text-color"));
		assert.equal(look.box, await token(page, "--control-bg", "background-color"));
		assert.equal(look.send, await token(page, "--btn-primary", "background-color"));
		assert.equal(look.sendText, await token(page, options.brand ? "--hub-brand-on" : "--neutral"));
		assert.match(look.font, /Hub Test Sans/);
		if (options.brand) assert.equal(look.send, "rgb(91, 91, 214)");
		await page.context().close();
	});
}

await check("a message is answered in the browser: no request leaves the page", async () => {
	const page = await open();
	await openPanel(page);
	const loaded = page.requests.length;

	const box = page.locator(".hub-ask-ai-chat-host textarea");
	await box.fill("Which orders are late?");
	await box.press("Enter");
	await page.waitForFunction(() => /Nothing was sent/.test(document.querySelector(".hub-ask-ai-chat-host").shadowRoot.textContent));

	assert.deepEqual(page.requests, [`${ORIGIN}/`, `${ORIGIN}/assets/hub_erp/frontend/ask_ai/ask_ai.js`]);
	assert.equal(page.requests.length, loaded);
	await page.context().close();
});

await check("CopilotKit's styles stay in the chat's shadow root: the Desk's own elements keep their look", async () => {
	const page = await open();
	// `--hub-page-right` is ask_ai.css's own: it is the panel's width while the panel is open, on every element.
	const look = () => page.evaluate(() => {
		const style = getComputedStyle(document.querySelector("#small-search-button"));
		return [...style].filter((property) => property !== "--hub-page-right").map((property) => `${property}: ${style.getPropertyValue(property)}`);
	});
	const before = await look();

	await openPanel(page);

	assert.deepEqual(await look(), before);
	await page.context().close();
});

await check("on a phone the panel is the full width of the screen", async () => {
	const page = await open({ width: 390, height: 844 });
	await openPanel(page);

	const panel = await page.locator(".hub-ask-ai-panel").boundingBox();
	assert.equal(panel.x, 0);
	assert.equal(panel.width, 390);
	await page.context().close();
});

await browser.close();
if (failed) {
	console.error(`${failed} check(s) failed. If CopilotKit changed, read docs/erp-app/ask-ai/index.md against frontend/src/pages/ask_ai/.`);
	process.exit(1);
}
