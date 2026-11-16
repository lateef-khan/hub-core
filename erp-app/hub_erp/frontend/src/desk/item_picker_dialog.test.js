// License: MIT
// The item picker of a case and of a Warranty Claim (`hub_erp.item_explorer.pick` in hub_erp/public/js/item_explorer.bundle.js),
// opened in a small fake of Desk's Dialog. Tested here because the bundle needs this package's Vue (see item_explorer_grid.test.js).
import { expect, it, vi } from "vitest";

import { deskCalls } from "../shared/test-support.js";

// Desk's `__` (frappe/public/js/frappe/translate.js): a row with a context is found as `text:context`, and a text with no
// translation stays as it is. `rows` are the rows of the apps' translations files for the user's language.
function translator(rows) {
	const messages = Object.fromEntries(rows.map(([text, translated, context]) => [context ? `${text}:${context}` : text, translated]));
	return (text, _replace, context = null) => (context && messages[`${text}:${context}`]) || messages[text] || text;
}

// What the picker uses of Desk's Dialog: the fields it was given, by name, each with a wrapper the picker shows or hides.
class Dialog {
	constructor(options) {
		Object.assign(this, options);
		const wrapper = () => ({ toggle: vi.fn(), empty: vi.fn(), html: vi.fn() });
		this.fields_dict = Object.fromEntries(
			options.fields.filter((df) => df.fieldname).map((df) => [df.fieldname, { df, $wrapper: wrapper(), merge_duplicates: (rows) => rows }])
		);
		this.$wrapper = { addClass: vi.fn() };
	}
	set_df_property() {}
	set_value() {
		return Promise.resolve();
	}
	get_value() {
		return "";
	}
	show() {}
}

it("labels the picker's BOM box from the translation row with the context Item Explorer, and lists the BOM search", async () => {
	globalThis.__ = translator([["BOM", "Part List", "Item Explorer"]]);
	globalThis.hub_erp = { item_explorer: {} };
	globalThis.frappe = {
		provide: () => {},
		ui: { Dialog },
		utils: { escape_html: (text) => text },
		model: { user_settings: { get: () => new Promise(() => {}) } },
		// The server's answers never come: this test reads the dialog as it opens.
		...deskCalls(() => new Promise(() => {})),
	};
	await import("../../../hub_erp/public/js/item_explorer.bundle.js");

	const dialog = hub_erp.item_explorer.pick({ title: "Send items", serial_no: "SN-1", primary_label: "Send", onDone: () => {} });

	const bom = dialog.fields_dict.bom.df;
	expect(bom).toMatchObject({ label: "Part List", fieldtype: "Link", options: "BOM" });
	expect(bom.get_query()).toEqual({ query: "hub_erp.item_explorer.api.search_boms" });
});
