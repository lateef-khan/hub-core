// License: MIT
// The item picker's drawing (`hub_erp.item_explorer.pick` in hub_erp/public/js/item_explorer.bundle.js), with the grid mounted
// and the server answering. A file of its own: the page's one store of answers (data/store.js) lives as long as the file, and
// item_picker_dialog.test.js leaves calls there that never answer.
import { flushPromises } from "@vue/test-utils";
import { expect, it, vi } from "vitest";

vi.hoisted(() => {
	globalThis.hub_erp = { item_explorer: {} };
	globalThis.frappe = { provide: () => {} };
});

// See item_picker_dialog.test.js for why the bundle is a static import.
import "../../../hub_erp/public/js/item_explorer.bundle.js";
import { deskCalls } from "../shared/test-support.js";

// A machine: a top row of the grid with no BOM chosen, as `api.get_page` sends it (see item_explorer_grid.test.js).
const MACHINE = { key: "TM-100", kind: "machine", item_code: "TM-100", item_name: "Treadmill", has_children: 1, indent: 0 };

// Desk's Dialog as far as the picker drives it once the server answers: a value per field, a change that runs the field's
// `change` as Desk's controls do, and wrappers the grid mounts in.
class Dialog {
	constructor(options) {
		Object.assign(this, options);
		this.values = {};
		this.fields_dict = Object.fromEntries(
			options.fields
				.filter((df) => df.fieldname)
				.map((df) => [df.fieldname, { df, $wrapper: $("<div></div>").appendTo(document.body), merge_duplicates: (rows) => rows }])
		);
		this.$wrapper = { addClass: vi.fn() };
	}
	set_df_property() {}
	show() {}
	set_value(name, value) {
		const changed = this.values[name] !== value;
		this.values[name] = value;
		if (changed) this.fields_dict[name].df.change?.();
		return Promise.resolve();
	}
	get_value(name) {
		return this.values[name] || "";
	}
}

it("opens the drawing of a machine row's BOM when its drawing icon is clicked, as the page does", async () => {
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(400);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(800);
	globalThis.$ = (await import("../../../node_modules/jquery/dist/jquery.js")).default;
	globalThis.__ = (text) => text;
	// A case whose serial's model has no default BOM: the grid lists the machines, and the treadmill has a drawing.
	const answers = {
		"hub_erp.service.send_items.picker_filters": { bom: "" },
		"hub_erp.item_explorer.api.get_columns": [{ fieldname: "item_code", label: "Item", fieldtype: "Link" }],
		"hub_erp.item_explorer.api.get_page": {
			rows: [{ ...MACHINE, bom: "BOM-TM-100", drawing: 1 }],
			total: 1,
			next_start: null,
			max_page_length: 500,
		},
		"hub_erp.exploded_view.api.drawings_for_bom": [{ view: "EV-TM-100", title: "Treadmill" }],
	};
	const require = vi.fn(() => new Promise(() => {}));
	globalThis.frappe = {
		provide: () => {},
		ui: { Dialog },
		utils: { escape_html: (text) => text },
		model: { user_settings: { get: async () => ({}), save: vi.fn() } },
		router: { slug: (doctype) => doctype.toLowerCase().replace(/ /g, "-") },
		require,
		boot: { lang: "en" },
		// The drawing's own calls never answer: this test reads which drawing the picker opens.
		...deskCalls((method) => (method in answers ? answers[method] : new Promise(() => {}))),
	};

	const dialog = hub_erp.item_explorer.pick({ title: "Send items", serial_no: "SN-1", primary_label: "Send", onDone: () => {} });
	await flushPromises();
	document.querySelector(".pe-drawing").click();
	await flushPromises();

	expect(dialog.get_value("bom")).toBe("BOM-TM-100");
	expect(dialog.get_value("view")).toBe("List + Drawing");
	expect(document.querySelector(".item-explorer-drawing").hidden).toBe(false);
	expect(require).toHaveBeenCalledWith(["exploded_view.bundle.js", "exploded_view.bundle.css"]);
});
