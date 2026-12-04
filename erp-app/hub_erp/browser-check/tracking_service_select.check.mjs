// License: MIT
// A browser check of the Service list of Tracking Settings on a real site: the list must offer the tracking
// providers the installed apps list (EasyPost is hub_erp's own) wherever a row is edited. It checks a new row and a
// saved row, each in the table and in the row's own form ("Editing Row"), after the page is opened fresh.
//
// The form fills the list when it loads, because the names come from the installed apps. In v0.40.1 the list was
// empty: the form filled it before the table was drawn, so nothing took the names.
//
// It is for a test site. It refuses to run when Tracking Settings already has rows, so it never touches a saved key. It
// adds one EasyPost row with a made-up key, and at the end it removes the rows it added (it saves an empty table).
//
//   erp-app/test-site/test-site.sh start <name> erp-app/hub_erp
//   SITE_URL=http://127.0.0.1:<port> npm run check:tracking
//
// SITE_USER and SITE_PASSWORD default to the test site's Administrator / admin. Chrome is the browser: Google Chrome on
// the PATH's usual places, or CHROME_PATH.

import assert from "node:assert/strict";

import { chromium } from "playwright-core";

const site = process.env.SITE_URL;
if (!site) {
	console.error("Set SITE_URL to a test site with hub_erp installed (erp-app/test-site/test-site.sh start).");
	process.exit(2);
}
const user = process.env.SITE_USER || "Administrator";
const password = process.env.SITE_PASSWORD || "admin";
const PROVIDER = "EasyPost";
// The framework's Select has no data-fieldname of its own; the control around it has.
const SERVICE = '.frappe-control[data-fieldname="service"] select';

const browser = await chromium.launch(
	process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" }
);
const page = await browser.newPage();
const failures = [];

async function check(name, fn) {
	try {
		await fn();
		console.log(`ok   ${name}`);
	} catch (error) {
		failures.push(name);
		console.log(`FAIL ${name}\n     ${error.message.split("\n")[0]}`);
	}
}

async function openSettings() {
	await page.goto(`${site}/app/tracking-settings`);
	await page.waitForFunction(() => window.cur_frm?.doctype === "Tracking Settings" && !window.cur_frm.is_dirty());
	// The form's own scripts run after the table is drawn; wait until the page is idle.
	await page.waitForLoadState("networkidle");
}

const serviceOptions = (scope) =>
	page.$eval(`${scope} ${SERVICE}`, (select) => [...select.options].map((option) => option.value));

const tableRow = (idx) => `.frappe-control[data-fieldname="tracking_services"] .grid-body .grid-row[data-idx="${idx}"]`;

async function tableOptions(idx) {
	await page.click(`${tableRow(idx)} .grid-static-col[data-fieldname="service"]`);
	await page.waitForSelector(`${tableRow(idx)} ${SERVICE}`, { state: "attached" });
	return serviceOptions(tableRow(idx));
}

async function rowFormOptions(idx) {
	await page.click(`${tableRow(idx)} .btn-open-row`);
	await page.waitForSelector(`.grid-row-open .form-in-grid ${SERVICE}`, { state: "visible" });
	const options = await serviceOptions(".grid-row-open .form-in-grid");
	await page.keyboard.press("Escape");
	await page.waitForSelector(".grid-row-open", { state: "detached" });
	return options;
}

async function rowsOnServer() {
	return page.evaluate(async () => {
		const { message } = await frappe.call("frappe.client.get", { doctype: "Tracking Settings" });
		return message.tracking_services || [];
	});
}

async function saveRows(rows) {
	await page.evaluate(async (rows) => {
		const doc = await frappe.db.get_doc("Tracking Settings");
		doc.tracking_services = rows;
		await frappe.call("frappe.client.save", { doc });
	}, rows);
}

try {
	const login = await page.request.post(`${site}/api/method/login`, { form: { usr: user, pwd: password } });
	assert.ok(login.ok(), `signing in as ${user} failed: ${login.status()}`);

	await openSettings();
	if ((await rowsOnServer()).length) {
		console.error("Tracking Settings already has rows. Run this check on a test site with no tracking rows.");
		await browser.close();
		process.exit(2);
	}

	await page.click('.frappe-control[data-fieldname="tracking_services"] .grid-add-row');
	await check("a new row in the table offers EasyPost", async () => {
		assert.ok((await tableOptions(1)).includes(PROVIDER));
	});
	await check("a new row's own form offers EasyPost", async () => {
		assert.ok((await rowFormOptions(1)).includes(PROVIDER));
	});

	await saveRows([{ service: PROVIDER, api_key: "browser-check-not-a-key" }]);
	await openSettings();
	await check("a saved row in the table offers EasyPost and shows it", async () => {
		assert.ok((await tableOptions(1)).includes(PROVIDER));
		assert.equal(await page.$eval(`${tableRow(1)} ${SERVICE}`, (select) => select.value), PROVIDER);
	});
	await check("a saved row's own form offers EasyPost", async () => {
		assert.ok((await rowFormOptions(1)).includes(PROVIDER));
	});

	await saveRows([]);
} finally {
	await browser.close();
}

if (failures.length) {
	console.error(`\n${failures.length} check(s) failed.`);
	process.exit(1);
}
console.log("\nAll checks passed.");
