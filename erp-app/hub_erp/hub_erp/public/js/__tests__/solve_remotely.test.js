import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// A stand-in for Desk's dialog: it keeps the fields and the primary action it was made with.
function load(server = vi.fn().mockResolvedValue({})) {
	const dialogs = [];
	class Dialog {
		constructor(options) {
			Object.assign(this, options);
			this.show = vi.fn();
			this.hide = vi.fn();
			dialogs.push(this);
		}
	}
	const { hub_erp } = runDeskScript("solve_remotely.js", { server, frappe: { ui: { Dialog } } });
	return { service: hub_erp.service, dialogs, server };
}

const form = (dirty = false) => ({
	doc: { name: "ISS-1" },
	is_dirty: () => dirty,
	save: vi.fn().mockResolvedValue(undefined),
	reload_doc: vi.fn(),
});

describe("Solved remotely", () => {
	it("asks for the Resolution Type, from the types that are not disabled, and for what was done", async () => {
		const { service, dialogs } = load();
		await service.solve_remotely(form());
		const [dialog] = dialogs;
		const [type, resolution] = dialog.fields;
		expect([type.fieldtype, type.options, type.reqd]).toEqual(["Link", "Resolution Type", undefined]);
		expect(type.get_query()).toEqual({ filters: { disabled: 0 } });
		expect(resolution.reqd).toBe(1);
		expect(dialog.primary_action_label).toBe("Close case");
		expect(dialog.show).toHaveBeenCalledOnce();
	});

	it("closes the case with the answers, then reloads the form", async () => {
		const { service, dialogs, server } = load();
		const frm = form();
		await service.solve_remotely(frm);
		await dialogs[0].primary_action({ resolution_type: "Reset or setting", resolution: "Reset the console." });
		expect(server).toHaveBeenCalledWith("hub_erp.service.solve_remotely.solve", {
			issue: "ISS-1",
			resolution: "Reset the console.",
			resolution_type: "Reset or setting",
		});
		expect(dialogs[0].hide).toHaveBeenCalledOnce();
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});

	it("keeps the dialog open when the server refuses", async () => {
		const { service, dialogs } = load(vi.fn().mockRejectedValue(new Error("has work")));
		const frm = form();
		await service.solve_remotely(frm);
		await expect(dialogs[0].primary_action({ resolution: "x" })).rejects.toThrow("has work");
		expect(dialogs[0].hide).not.toHaveBeenCalled();
		expect(frm.reload_doc).not.toHaveBeenCalled();
	});

	it("saves a changed form first, since the case is closed on the saved record", async () => {
		const { service, dialogs } = load();
		const frm = form(true);
		await service.solve_remotely(frm);
		expect(frm.save).toHaveBeenCalledOnce();
		expect(dialogs).toHaveLength(1);
	});
});
