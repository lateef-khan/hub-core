// @vitest-environment jsdom
// The Desk page script of Traces (hub_erp/page/traces/traces.js), run as the browser does against a small fake of
// Desk, so a test reads the file that ships: what it gives the page's app for a refusal and for a failed run's Error Log.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { describe, expect, it, vi } from "vitest";

const PAGE = path.join(path.dirname(fileURLToPath(import.meta.url)), "../../../hub_erp/page/traces/traces.js");

async function load() {
	const app = { show: vi.fn(), destroy: vi.fn() };
	const mount = vi.fn(() => app);
	const sandbox = {
		__: (text) => text,
		document,
		navigator: {},
		hub_erp: { traces: { mount }, data: { call: vi.fn() } },
		frappe: {
			pages: { "traces": {} },
			ui: { make_app_page: () => ({ main: [document.createElement("div")] }) },
			require: vi.fn(() => Promise.resolve()),
			get_route: () => ["traces"],
			boot: { sitename: "erp.example.com" },
			session: { user: "jane@example.com" },
			show_not_permitted: vi.fn(),
			set_route: vi.fn(),
		},
	};
	vm.createContext(sandbox);
	vm.runInContext(readFileSync(PAGE, "utf8"), sandbox, { filename: PAGE });
	await sandbox.frappe.pages["traces"].on_page_load({});
	return { app, options: mount.mock.calls[0][1], frappe: sandbox.frappe };
}

describe("the Traces Desk page", () => {
	it("takes the app down and shows the framework's own not-permitted screen for the page when a call is refused", async () => {
		const { app, options, frappe } = await load();

		options.notPermitted();

		expect(app.destroy).toHaveBeenCalled();
		expect(frappe.show_not_permitted).toHaveBeenCalledWith("traces");
	});

	it("opens the Error Log list filtered on the run's request id, the framework's trace id", async () => {
		const { options, frappe } = await load();

		options.openErrorLog("0f9e8d7c-6b5a-4938-8271-605f4e3d2c1b");

		expect(frappe.set_route).toHaveBeenCalledWith("List", "Error Log", { trace_id: "0f9e8d7c-6b5a-4938-8271-605f4e3d2c1b" });
	});
});
