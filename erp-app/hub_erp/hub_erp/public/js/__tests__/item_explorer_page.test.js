// @vitest-environment jsdom
// The Desk page script of the Item Explorer (hub_erp/page/item_explorer/item_explorer.js), run as the browser does against a
// small fake of Desk with real jQuery, so a test reads the file that ships.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import jQuery from "jquery";
import { afterEach, describe, expect, it, vi } from "vitest";
import { bomField } from "../item_explorer/bom_choice.js";

const PAGE = path.join(path.dirname(fileURLToPath(import.meta.url)), "../../../hub_erp/page/item_explorer/item_explorer.js");

// What Desk's page gives a script: a form for the boxes (`add_field` puts a box into the parent it is given, else into the form).
// A Link box's `set_value` checks the value on the server first, so it holds the value only a moment later.
function make_page() {
	const page_form = jQuery("<div class='page-form row hide'></div>");
	const fields = [];
	return {
		page_form,
		fields,
		fields_dict: {},
		main: jQuery("<div></div>"),
		btn_secondary: jQuery("<button></button>"),
		add_field: vi.fn(function (df, parent) {
			const box = jQuery(`<div class="box" data-fieldname="${df.fieldname}"></div>`).appendTo(parent || page_form);
			let value = "";
			const set_value = vi.fn((given) => new Promise((resolve) => setTimeout(() => resolve((value = given)))));
			const field = { df, get_value: () => value, set_value, wrapper: box[0] };
			fields.push(field);
			this.fields_dict[df.fieldname] = field;
			return field;
		}),
		set_secondary_action: vi.fn(),
		// Desk's page head: what it shows, by "group/label", and the button it gives back (a jQuery object).
		inner_toolbar: jQuery("<div></div>"),
		inner_buttons: new Map(),
		add_inner_button: vi.fn(function (label, _action, group) {
			const button = jQuery("<button></button>");
			this.inner_buttons.set(`${group || ""}/${label}`, button);
			return button;
		}),
		remove_inner_button: vi.fn(function (label, group) {
			this.inner_buttons.delete(`${group || ""}/${label}`);
		}),
		add_menu_item: vi.fn(),
	};
}

// Desk's FilterGroup in the part this page uses, as frappe/public/js/frappe/ui/filters/filter_list.js has it: its "x" clears the
// filters it holds, and does not call `on_change`.
class FilterGroup {
	constructor(options) {
		Object.assign(this, options);
		this.filters = [];
		this.filter_x_button.on("click", () => (this.filters = []));
	}
	add_filters_to_filter_group(filters) {
		this.filters = filters.map((filter) => [...filter]);
	}
	get_filters() {
		return this.filters;
	}
	update_filter_button() {}
}

// Desk's `__` (frappe/public/js/frappe/translate.js): a row with a context is found as `text:context`, and a text with no
// translation stays as it is. `rows` are the rows of the apps' translations files for the user's language.
function translator(rows) {
	const messages = Object.fromEntries(rows.map(([text, translated, context]) => [context ? `${text}:${context}` : text, translated]));
	return (text, _replace, context = null) => (context && messages[`${text}:${context}`]) || messages[text] || text;
}

// `bundle`: what `frappe.require` of the Item Explorer bundle gives back; a test holds it to keep the bundle loading.
// `explorer`: what the bundle's `hub_erp.item_explorer` answers in place of the defaults.
function load({ rows = [], route_options = null, bundle = Promise.resolve(), explorer = {} } = {}) {
	const page = make_page();
	const mount = vi.fn(() => ({ store: { filters: {} }, refresh: vi.fn() }));
	const sandbox = {
		__: translator(rows),
		$: jQuery,
		hub_erp: { item_explorer: { mount, showBomChoices: vi.fn(), bomField, drawingControl: () => null, ...explorer } },
	};
	sandbox.frappe = {
		pages: { "item-explorer": {} },
		ui: { make_app_page: vi.fn(() => page), FilterGroup },
		utils: { icon: (name) => `<svg data-icon="${name}"></svg>` },
		model: { with_doctype: vi.fn((doctype, done) => Promise.resolve(done && done())), user_settings: { get: vi.fn(() => Promise.resolve({})) } },
		require: vi.fn(() => bundle),
		route_options,
	};
	// The one door to the server (data/): a field's value is an object, every other read a list.
	sandbox.hub_erp.data = { read: vi.fn((first, method) => Promise.resolve(method === "frappe.client.get_value" ? {} : [])) };
	// The BOM box comes from item_explorer_bom_box.bundle.js, a module that reads Desk's `__` from the window.
	globalThis.__ = sandbox.__;
	vm.createContext(sandbox);
	vm.runInContext(readFileSync(PAGE, "utf8"), sandbox, { filename: PAGE });
	const wrapper = {};
	sandbox.frappe.pages["item-explorer"].on_page_load(wrapper);
	sandbox.frappe.pages["item-explorer"].on_page_show(wrapper);
	return { page, mount, hub_erp: sandbox.hub_erp, frappe: sandbox.frappe };
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

afterEach(() => delete globalThis.__);

describe("the BOM box of the Item Explorer page", () => {
	it("is labelled BOM when no app sets a label", async () => {
		const { page } = load();
		await settle();
		expect(page.fields_dict.bom.df.label).toBe("BOM");
	});

	it("takes the label from a translation row with the context Item Explorer, and leaves the other boxes alone", async () => {
		const { page } = load({ rows: [["BOM", "Part List", "Item Explorer"]] });
		await settle();
		expect(page.fields_dict.bom.df.label).toBe("Part List");
		expect(page.fields_dict.compare_with.df.label).toBe("Compare with");
	});

	it("shows the item over the BOM number in the choices of the BOM and Compare with boxes once the grid is up", async () => {
		const { page, hub_erp } = load();
		await settle();
		expect(hub_erp.item_explorer.showBomChoices.mock.calls.map(([field]) => field)).toEqual([
			page.fields_dict.bom,
			page.fields_dict.compare_with,
		]);
	});
});

describe("a link to the Item Explorer page", () => {
	it("fills the BOM box from the link's bom", async () => {
		const { page } = load({ route_options: { bom: "BOM-TM-100-001" } });
		await settle();
		expect(page.fields_dict.bom.set_value).toHaveBeenCalledWith("BOM-TM-100-001");
	});

	it("starts the grid on the link's bom and compare_with", async () => {
		const { mount } = load({ route_options: { bom: "BOM-TM-100-002", compare_with: "BOM-TM-100-001" } });
		await settle();
		await settle();

		expect(mount).toHaveBeenCalledTimes(1);
		const { bom, compare_with } = mount.mock.calls[0][1].filters;
		expect({ bom, compare_with }).toEqual({ bom: "BOM-TM-100-002", compare_with: "BOM-TM-100-001" });
	});
});

describe("the filter row of the Item Explorer page", () => {
	it("holds the four boxes, and beside them Desk's Filter button with its x, as a list view does, before the grid's bundle is in", () => {
		const { page } = load({ bundle: new Promise(() => {}) });
		const form = page.page_form;
		const boxes = form.children(".standard-filter-section").find(".box");
		expect(boxes.toArray().map((box) => box.dataset.fieldname)).toEqual(["item_group", "warehouse", "bom", "compare_with"]);
		const selector = form.children(".filter-section").children(".filter-selector");
		expect(selector.find("button.filter-button .button-label").text()).toBe("Filter");
		expect(selector.find("button.filter-x-button").attr("title")).toBe("Clear all filters");
		expect(form.hasClass("row")).toBe(false);
	});

	it("starts the grid with Disabled = No", async () => {
		const { mount } = load();
		await settle();
		expect(mount.mock.calls[0][1].filters.item_filters).toEqual([["Item", "disabled", "=", 0]]);
	});

	it("lists the disabled Items too once the x clears the filters", async () => {
		const { page, mount } = load();
		await settle();
		const grid = mount.mock.results[0].value;
		grid.store.filters = mount.mock.calls[0][1].filters;
		page.page_form.find(".filter-x-button").trigger("click");
		expect(grid.store.filters.item_filters).toEqual([]);
	});

	it("takes a click on the x while the grid's bundle is still loading, and starts the grid with the disabled Items too", async () => {
		let bundle_loaded;
		const { page, mount } = load({ bundle: new Promise((resolve) => (bundle_loaded = resolve)) });
		await settle();

		expect(() => page.page_form.find(".filter-x-button").trigger("click")).not.toThrow();

		bundle_loaded();
		await settle();
		expect(mount.mock.calls[0][1].filters.item_filters).toEqual([]);
	});
});

describe("the Drawing control in the page head", () => {
	// What the page head shows of the control: "Drawing", or the buttons of its group.
	const buttons = (page) => [...page.inner_buttons.keys()].filter((key) => key === "/Drawing" || key.startsWith("Drawing/"));
	const button = (page, key) => page.inner_buttons.get(key);
	// A link with a BOM: the page lists its drawings and draws the control.
	const open = async (explorer) => {
		const loaded = load({ route_options: { bom: "BOM-TM-100-001" }, explorer });
		await settle();
		await settle();
		return loaded;
	};

	it("is one Drawing button for a BOM with one view, pressed while it is open, with the hint for a user who never opened one", async () => {
		const { page } = await open({ drawingControl: () => ({ kind: "button", active: true }), showDrawingHint: () => true });

		expect(buttons(page)).toEqual(["/Drawing"]);
		expect(button(page, "/Drawing").hasClass("btn-primary")).toBe(true);
		expect(button(page, "/Drawing").attr("aria-pressed")).toBe("true");
		expect(page.inner_toolbar.find(".item-explorer-drawing-hint").text()).toBe("This BOM has a drawing");
	});

	it("is a Drawing group of the views for several, the open one marked, with Hide drawing, and no hint once a drawing was seen", async () => {
		const items = [
			{ title: "Front", view: "EV-1", active: true },
			{ title: "Back", view: "EV-2", active: false },
		];
		const { page } = await open({ drawingControl: () => ({ kind: "group", items, hide: true }), showDrawingHint: () => false });

		expect(buttons(page)).toEqual(["Drawing/Front", "Drawing/Back", "Drawing/Hide drawing"]);
		const [front, back] = [button(page, "Drawing/Front"), button(page, "Drawing/Back")];
		expect(front.hasClass("active")).toBe(true);
		expect(front.attr("aria-current")).toBe("true");
		expect(back.hasClass("active")).toBe(false);
		expect(back.attr("aria-current")).toBeUndefined();
		expect(page.inner_toolbar.find(".item-explorer-drawing-hint").length).toBe(0);
	});
});
