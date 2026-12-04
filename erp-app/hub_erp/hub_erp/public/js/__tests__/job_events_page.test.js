// @vitest-environment jsdom
// The Desk page script of Job Events (hub_erp/page/job_events/job_events.js), run as the browser does against a small fake of
// Desk, so a test reads the file that ships: what it gives the page's app for a refusal and for a failed run's Error Log.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { describe, expect, it, vi } from "vitest";

const PAGE = path.join(path.dirname(fileURLToPath(import.meta.url)), "../../../hub_erp/page/job_events/job_events.js");

// Desk's `moment` with moment-timezone, in the part the script uses: a moment written in a time zone.
function fakeMoment(ms) {
	let zone = "UTC";
	const moment = {
		tz: (name) => {
			zone = name;
			return moment;
		},
		format: () => {
			const parts = Object.fromEntries(
				new Intl.DateTimeFormat("en-GB", { timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" })
					.formatToParts(ms)
					.map((part) => [part.type, part.value])
			);
			return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`;
		},
	};
	return moment;
}
fakeMoment.tz = true;

async function load() {
	const app = { show: vi.fn(), destroy: vi.fn() };
	const mount = vi.fn(() => app);
	const sandbox = {
		__: (text) => text,
		document,
		navigator: {},
		moment: fakeMoment,
		hub_erp: { job_events: { mount }, data: { call: vi.fn() } },
		frappe: {
			pages: { "job-events": {} },
			ui: { make_app_page: () => ({ main: [document.createElement("div")] }) },
			require: vi.fn(() => Promise.resolve()),
			get_route: () => ["job-events"],
			boot: { sitename: "erp.example.com", time_zone: { system: "America/New_York", user: "Asia/Kolkata" } },
			session: { user: "jane@example.com" },
			show_not_permitted: vi.fn(),
			set_route: vi.fn(),
		},
	};
	vm.createContext(sandbox);
	vm.runInContext(readFileSync(PAGE, "utf8"), sandbox, { filename: PAGE });
	await sandbox.frappe.pages["job-events"].on_page_load({});
	return { app, options: mount.mock.calls[0][1], frappe: sandbox.frappe };
}

describe("the Job Events Desk page", () => {
	it("takes the app down and shows the framework's own not-permitted screen for the page when a call is refused", async () => {
		const { app, options, frappe } = await load();

		options.notPermitted();

		expect(app.destroy).toHaveBeenCalled();
		expect(frappe.show_not_permitted).toHaveBeenCalledWith("job-events");
	});

	it("opens the Error Log list filtered on the job's method and the time span, in the site's own time zone", async () => {
		const { options, frappe } = await load();

		// 3 Dec 2026, 11:58:04 and 12:02:48 UTC: 06:58:04 and 07:02:48 in New York.
		options.openErrorLog("acme_custom.mail.jobs.draft_replies", Date.parse("2026-12-03T11:58:04Z"), Date.parse("2026-12-03T12:02:48Z"));

		expect(frappe.set_route).toHaveBeenCalledWith("List", "Error Log", {
			method: "acme_custom.mail.jobs.draft_replies",
			creation: ["Between", ["2026-12-03 06:58:04", "2026-12-03 07:02:48"]],
		});
	});
});
