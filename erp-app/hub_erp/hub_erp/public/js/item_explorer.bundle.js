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
const SETTINGS = "item-explorer";
const QUOTE_DELAY_MS = 300;
const MAKE_DOCTYPES = ["Sales Order", "Material Request", "Purchase Order"];

function mount(host, options) {
	const picked = () => [...store.picks.values()].map((pick) => ({ ...pick }));
	const store = reactive({
		filters: options.filters || {},
		pageSize: pageSizeFor(options.pageSize),
		columnFilters: {},
		maxPageLength: 0,
		refreshes: 0,
		busy: false,
		picks: new Map(),
		sheetOpen: false,
		sheetHeight: SHEET_START_PX,
		makeTargets: options.make ? MAKE_DOCTYPES : [],
		onMake: (doctype) => make_order(doctype, picked()),
		focus: null,
		focusFound: null,
		quote: null,
		onPick: null,
		onOpenDrawing: null,
	});
	const queryClient = vueClient();
	const app = createApp(ItemExplorer, { store, columns: toColumns(options.columns) });
	app.use(VueQueryPlugin, { queryClient });
	app.mount(host);
	const stopSpinning = watch(() => store.busy, (busy) => showBusy(options.refreshButton, busy), { immediate: true });
	return {
		store,
		picked,
		watch: (getter, callback) => watch(() => getter(store), callback),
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

function pick({ title, serial_no, customer, quote_args, primary_label, onDone }) {
	let grid = null;
	let pane = null;
	let views = [];
	let openView = "";
	let drawingHost = null;
	let viewsToken = 0;
	let paneToken = 0;
	let quoteToken = 0;
	let shown = VIEW_LIST;
	let wantDrawing = false;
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
					openButton: frappe.boot.hub_erp_item_explorer?.open_item !== false,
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
