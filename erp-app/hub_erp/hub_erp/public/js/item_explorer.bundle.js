// License: MIT
// The Item Explorer's grid: a Vue app (TanStack Table, Virtual and Query) that the Desk page `item-explorer` mounts, and that
// the item picker of a case and of a Warranty Claim mounts in a dialog (`pick`).
// Vue is the framework's own copy, found by the bundle build (see package.json).
import { createApp, reactive, watch } from "vue";
import { VueQueryPlugin } from "@tanstack/vue-query";
import { keyOf, read } from "./data/index.js";
import { vueClient } from "./data/vue.js";
import "./explorer_grid/grid.css";
import { showBusy } from "./explorer_grid/busy_button.js";
import ItemExplorer from "./item_explorer/ItemExplorer.vue";
import { toColumns } from "./item_explorer/columns.js";
import { add_to_table, make_order } from "./item_explorer/add_to_table.js";
import { pageSizeFor } from "./explorer_grid/paging.js";
import { SHEET_START_PX } from "./explorer_grid/picks.js";
import { debounce } from "./explorer_grid/column_filters.js";
import { invalidPicks } from "./item_explorer/picks.js";
import { CHILDREN_METHOD, PAGE_METHOD } from "./item_explorer/query_keys.js";
import { VIEW_DRAWING, VIEW_LIST, linesOf, quotable, quoteOf, startView, totalsText } from "./item_explorer/picker.js";
import { bomField, showBomChoices } from "./item_explorer/bom_choice.js";
import { mountDrawingPane } from "./item_explorer/drawing_pane.js";
import { drawingControl, showDrawingHint, viewToOpen } from "./item_explorer/drawing_button.js";

const API = "hub_erp.item_explorer.api";
const DRAWING_API = "hub_erp.exploded_view.api";
const PICKER_API = "hub_erp.service.send_items";
// The page's user settings (Desk keeps them per user, by this name): the picker keeps the view the user chose here.
const SETTINGS = "item-explorer";
// The delay between the last change of the picks and the call that prices them.
const QUOTE_DELAY_MS = 300;
// What the Make menu of the Picked tray's bar opens, on the page.
const MAKE_DOCTYPES = ["Sales Order", "Material Request", "Purchase Order"];

// `host` is an element the page made for the grid: Vue empties what it mounts on, and Desk's filter row is in the
// page's own main element. `options`: `columns` (the server's), `filters`, `pageSize`, `refreshButton` (the page's Refresh button, which spins while the grid loads), and `make` (the page: the tray's bar
// has the Make menu).
function mount(host, options) {
	// The picked parts, in the order they were picked: `{item_code, item_name, qty, stock_uom, source, available,
	// alternatives}`.
	const picked = () => [...store.picks.values()].map((pick) => ({ ...pick }));
	// The page's filter controls write `store.filters`; the grid reads it.
	const store = reactive({
		filters: options.filters || {},
		pageSize: pageSizeFor(options.pageSize),
		// The text typed under the column headings, `{column: text}`; the grid writes it, and sends it with `filters`.
		columnFilters: {},
		maxPageLength: 0,
		refreshes: 0,
		// True while the grid loads rows; the page's Refresh button spins by it.
		busy: false,
		// The parts the user ticked, by item code (see picks.js), and whether the Picked tray's sheet is open, and how tall.
		picks: new Map(),
		sheetOpen: false,
		sheetHeight: SHEET_START_PX,
		// The Make menu of the tray's bar: what it opens, and what a choice calls (the doctype).
		makeTargets: options.make ? MAKE_DOCTYPES : [],
		onMake: (doctype) => make_order(doctype, picked()),
		// The Drawing pane (drawing_link.js): the rows it asks the grid to highlight, whether the grid found one, and what the
		// grid calls with the rows the user ticked.
		focus: null,
		focusFound: null,
		// The picker's quote for the picked items (picker.js `quoteOf`), or null.
		quote: null,
		onPick: null,
		// What the grid calls when the user clicks the drawing icon of a row (the row): the page chooses the row's BOM and opens
		// its drawing.
		onOpenDrawing: null,
	});
	// The page's one store (data/store.js): the grid's rows are kept with every other answer of the page.
	const queryClient = vueClient();
	const app = createApp(ItemExplorer, { store, columns: toColumns(options.columns) });
	app.use(VueQueryPlugin, { queryClient });
	app.mount(host);
	const stopSpinning = watch(() => store.busy, (busy) => showBusy(options.refreshButton, busy), { immediate: true });
	return {
		store,
		picked,
		// Calls `callback` when what `getter(store)` returns changes. Returns the function that stops it.
		watch: (getter, callback) => watch(() => getter(store), callback),
		// Forget the grid's kept rows and read the first page again (the stock changed).
		refresh: () => {
			store.refreshes++;
			return Promise.all([PAGE_METHOD, CHILDREN_METHOD].map((method) => queryClient.resetQueries({ queryKey: keyOf("Item", method) })));
		},
		destroy: () => {
			stopSpinning();
			app.unmount();
		},
	};
}

// The explorer in a dialog, opened on the default BOM of `serial_no`'s model (`send_items.picker_filters`), with the Drawing
// pane beside the grid when the BOM has a drawing: the user picks "List" or "List + Drawing", and the choice is remembered. The
// tray says for each picked item whether it is covered and what the customer pays, and the dialog's last line the totals
// (`send_items.quote`, for `serial_no` and `customer`, and `quote_args`: the case's `issue` or the claim's Issue Date as
// `on_date`, so a line is covered as the unit's coverage on the claim's day covers its Item). The primary button calls `onDone(picks, dialog)`, with the picks as
// `grid.picked()` gives them, once at least one is picked with a quantity above 0.
function pick({ title, serial_no, customer, quote_args, primary_label, onDone }) {
	let grid = null;
	let pane = null;
	let views = [];
	let openView = "";
	let drawingHost = null;
	let viewsToken = 0;
	let paneToken = 0;
	let quoteToken = 0;
	// The view the box holds. A change to another one is the user's choice, and is remembered; the view the picker opens with
	// is not.
	let shown = VIEW_LIST;
	// The user clicked a row's drawing icon: the drawing of that row's BOM opens when its views come.
	let wantDrawing = false;
	// The user closed the dialog before the first answers came.
	let closed = false;
	const stops = [];
	const settings = () => frappe.model.user_settings[SETTINGS] || {};

	const closePane = () => {
		paneToken++;
		if (pane) pane.destroy();
		pane = null;
		openView = "";
		if (drawingHost) drawingHost.hidden = true;
	};
	const openPane = (name) => {
		if (!name || (pane && openView === name)) return;
		closePane();
		const token = ++paneToken;
		openView = name;
		drawingHost.hidden = false;
		Promise.all([
			read("Exploded View", `${DRAWING_API}.get_view`, { name }),
			frappe.require(["exploded_view.bundle.js", "exploded_view.bundle.css"]),
		]).then(
			([view]) => {
				if (token !== paneToken) return;
				pane = mountDrawingPane(drawingHost, {
					grid,
					view,
					onClose: () => dialog.set_value("view", VIEW_LIST),
					mountViewer: hub_erp.exploded_view.mount,
					partInfo: (item_codes) => read("Item", `${DRAWING_API}.get_part_info`, { item_codes }),
					translate: __,
					locale: frappe.boot.lang,
				});
			},
			() => token === paneToken && closePane()
		);
	};
	const viewChanged = () => {
		const view = dialog.get_value("view") || shown;
		if (view !== shown) {
			shown = view;
			frappe.model.user_settings.save(SETTINGS, "picker_view", view);
		}
		const wanted = view === VIEW_DRAWING;
		const name = dialog.get_value("drawing") || views[0]?.view || "";
		if (wanted) openPane(name);
		else closePane();
	};
	// The views of the chosen BOM: the controls show only when it has a drawing.
	const bomChanged = () => {
		const bom = dialog.get_value("bom") || "";
		if (!grid || bom === grid.store.filters.bom) return;
		grid.store.filters = { ...grid.store.filters, bom };
		syncViews(bom);
	};
	const syncViews = (bom) => {
		const token = ++viewsToken;
		closePane();
		views = [];
		showViewControls();
		if (!bom) return;
		read("Exploded View", `${DRAWING_API}.drawings_for_bom`, { bom }).then(
			(found) => {
				if (token !== viewsToken) return;
				views = found;
				showViewControls();
				shown = wantDrawing && found.length ? VIEW_DRAWING : startView(found, settings().picker_view);
				wantDrawing = false;
				Promise.all([
					dialog.set_value("drawing", found.length ? found[0].view : ""),
					dialog.set_value("view", shown),
				]).then(viewChanged);
			},
			() => {}
		);
	};
	// The boxes are hidden by their wrappers: a Select made with `hidden` and shown later by its `hidden` property had no
	// options in the framework version 16.
	const showViewControls = () => {
		dialog.fields_dict.view.$wrapper.toggle(views.length > 0);
		dialog.fields_dict.drawing.$wrapper.toggle(views.length > 1);
		dialog.set_df_property("drawing", "options", views.map((view) => view.view).join("\n"));
	};

	const refreshQuote = debounce(() => {
		if (!grid) return;
		const picks = quotable(grid.picked());
		const token = ++quoteToken;
		if (!picks.length) {
			grid.store.quote = null;
			dialog.fields_dict.totals.$wrapper.empty();
			return;
		}
		read("Item", `${PICKER_API}.quote`, { ...quote_args, items: linesOf(picks), serial_no, customer }).then((answer) => {
			if (token !== quoteToken || !grid) return;
			const money = (amount) => format_currency(amount, answer.currency);
			grid.store.quote = quoteOf(answer);
			dialog.fields_dict.totals.$wrapper.html($('<div class="ip-totals"></div>').text(totalsText(answer, money, __)));
		});
	}, QUOTE_DELAY_MS);

	const dialog = new frappe.ui.Dialog({
		title,
		size: "extra-large",
		fields: [
			bomField(bomChanged),
			{ fieldtype: "Column Break" },
			{
				fieldname: "view",
				label: __("View"),
				fieldtype: "Select",
				options: [VIEW_LIST, VIEW_DRAWING].join("\n"),
				default: VIEW_LIST,
				change: viewChanged,
			},
			{ fieldname: "drawing", label: __("Drawing"), fieldtype: "Select", change: viewChanged },
			{ fieldtype: "Section Break" },
			{ fieldtype: "HTML", fieldname: "grid" },
			{ fieldtype: "HTML", fieldname: "totals" },
		],
		primary_action_label: primary_label,
		primary_action: () => {
			const picks = grid ? grid.picked() : [];
			if (!picks.length) return frappe.msgprint(__("Pick at least one item first."));
			const bad = invalidPicks(picks);
			if (bad.length) return frappe.msgprint(__("Qty must be more than 0: {0}", [bad.map((one) => one.item_code).join(", ")]));
			onDone(picks, dialog);
		},
	});
	dialog.$wrapper.addClass("ip-dialog");
	showBomChoices(dialog.fields_dict.bom, frappe.utils.escape_html);
	// Desk puts the cursor in the first box, which for a Link opens its list over the grid.
	dialog.focus_on_first_input = () => {};
	showViewControls();
	dialog.onhide = () => {
		closed = true;
		refreshQuote.cancel();
		stops.forEach((stop) => stop());
		closePane();
		if (grid) grid.destroy();
		grid = null;
	};
	dialog.show();
	Promise.all([
		read("Serial No", `${PICKER_API}.picker_filters`, { serial_no }),
		read("Item", `${API}.get_columns`),
		frappe.model.user_settings.get(SETTINGS),
	]).then(([found, columns, saved]) => {
		if (closed) return;
		frappe.model.user_settings[SETTINGS] = saved;
		const split = $('<div class="item-explorer-split"></div>').appendTo(dialog.fields_dict.grid.$wrapper);
		const host = $('<div class="item-explorer"></div>').appendTo(split).get(0);
		drawingHost = $('<div class="item-explorer-drawing" hidden></div>').appendTo(split).get(0);
		grid = mount(host, {
			columns,
			filters: { item_group: "", warehouse: "", bom: found.bom, compare_with: "", item_filters: [["Item", "disabled", "=", 0]] },
		});
		// The drawing icon of a machine row, as on the page: the row's BOM is chosen and its drawing opens beside the grid.
		grid.store.onOpenDrawing = (row) => {
			if (!row.bom) return;
			if (row.bom === (dialog.get_value("bom") || "") && views.length) return dialog.set_value("view", VIEW_DRAWING);
			wantDrawing = true;
			dialog.set_value("bom", row.bom);
		};
		stops.push(grid.watch((store) => JSON.stringify([...store.picks.values()].map((one) => [one.item_code, one.qty])), refreshQuote));
		dialog.set_value("bom", found.bom).then(() => syncViews(found.bom));
	});
	return dialog;
}

frappe.provide("hub_erp.item_explorer");
hub_erp.item_explorer.mount = mount;
hub_erp.item_explorer.pageSizeFor = pageSizeFor;
hub_erp.item_explorer.mountDrawing = mountDrawingPane;
hub_erp.item_explorer.drawingControl = drawingControl;
hub_erp.item_explorer.showDrawingHint = showDrawingHint;
hub_erp.item_explorer.viewToOpen = viewToOpen;
hub_erp.item_explorer.make_order = make_order;
hub_erp.item_explorer.add_to_table = add_to_table;
hub_erp.item_explorer.pick = pick;
