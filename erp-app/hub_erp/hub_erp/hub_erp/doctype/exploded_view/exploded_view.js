// License: MIT
// The Exploded View form: the buttons, the red rows of callouts that name no BOM line, and the hotspot editor (the viewer of
// the bundle exploded_view.bundle.js with `createEditor`, in the "Edit on the Drawing" section). The editor changes the rows of the
// Hotspots table on the form, so the record is saved the way any record is: Save, or Ctrl+S.
const API = "hub_erp.exploded_view.api";
const HOTSPOT = "Exploded View Hotspot";

frappe.ui.form.on("Exploded View", {
	setup(frm) {
		frm.ev_bundle = frappe.require(["exploded_view.bundle.js", "exploded_view.bundle.css"]);
		// The BOM is one of the machine's own, and not a cancelled one.
		frm.set_query("bom", () => ({ filters: { item: frm.doc.item, docstatus: ["!=", 2] } }));
		// The import runs in the background and says when it is done.
		frappe.realtime.on("exploded_view_import", (data) => {
			if (data.name === frm.doc.name) frm.reload_doc();
		});
	},
	item(frm) {
		frm.set_value("bom", null);
	},
	// A turn chosen here shows on the editor at once, before the record is saved.
	turn(frm) {
		if (frm.ev_editor && frm.ev_view) show_editor(frm, frm.ev_view);
	},
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.drawing) {
			frm.add_custom_button(__("Open in the viewer"), () => frappe.set_route("exploded-view-viewer", frm.doc.name));
		}
		if (frm.doc.drawing && !frm.is_dirty()) {
			frm.add_custom_button(__("Import from PDF"), () => import_from_pdf(frm));
		}
		if (["Queued", "Running"].includes(frm.doc.import_status)) {
			frm.dashboard.set_headline(__("The import is {0}. The page shows the result when it is done.", [__(frm.doc.import_status)]));
		}
		if ((frm.doc.hotspots || []).length) {
			frm.add_custom_button(__("Mark all as checked"), () => mark_checked(frm), __("Hotspots"));
		}
		read_view(frm);
	},
	// A saved record is the start of the editor's undo: its rows have new names, and what was saved is not taken back by Ctrl+Z.
	after_save(frm) {
		const live = frm.ev_editor;
		if (!live) return;
		const rows = frm.doc.hotspots || [];
		live.rowOf = new Map(rows.map((row) => [row.name, row.name]));
		live.editor.reset(hub_erp.exploded_view.rows.spotsFromRows(rows));
	},
	// A number typed in the editor and not yet left (Ctrl+S in the field) goes to its row before the record is checked.
	validate(frm) {
		const live = frm.ev_editor;
		if (live && live.host.contains(document.activeElement)) document.activeElement.blur();
	},
	on_hide(frm) {
		unmount_editor(frm);
	},
});

// A row changed, added or removed in the Hotspots grid (or by "Mark all as checked") is what the editor shows next.
frappe.ui.form.on(HOTSPOT, {
	...Object.fromEntries(["callout_number", "x", "y", "w", "h", "anchors", "checked"].map((field) => [field, (frm) => sync_editor(frm)])),
	hotspots_add: (frm) => sync_editor(frm),
	hotspots_remove: (frm) => sync_editor(frm),
});

function import_from_pdf(frm) {
	const checked = (frm.doc.hotspots || []).filter((row) => row.checked).length;
	const keep = checked
		? __("The {0} checked callouts stay. The other callouts are replaced.", [checked])
		: __("Callouts already on the drawing are replaced.");
	frappe.confirm(`${__("Read the PDF and make the drawing and its callouts?")} ${keep}`, () => {
		frappe.call({
			method: "hub_erp.exploded_view.job.import_from_pdf",
			args: { name: frm.doc.name },
			freeze: true,
			callback: () => frm.reload_doc(),
		});
	});
}

function mark_checked(frm) {
	(frm.doc.hotspots || []).forEach((row) => frappe.model.set_value(row.doctype, row.name, "checked", 1));
	frm.dirty();
}

// The view as the viewer reads it, with the BOM lines joined, for the red rows and the editor. One call serves both. An
// answer for a record the user has left is dropped.
function read_view(frm) {
	const name = frm.doc.name;
	const token = (frm.ev_token = (frm.ev_token || 0) + 1);
	if ((frm.doc.hotspots || []).length === 0 && !editor_is_ready(frm)) return unmount_editor(frm);
	frappe.call({
		method: `${API}.get_view`,
		args: { name },
		callback: ({ message }) => {
			if (!message || token !== frm.ev_token || frm.doc.name !== name) return;
			frm.ev_view = message;
			mark_unmatched(frm, message);
			frm.ev_bundle.then(() => token === frm.ev_token && show_editor(frm, message));
		},
	});
}

// A callout that names no BOM line is the thing to look at first: show its row in red, and say how many.
function mark_unmatched(frm, view) {
	if (!view.callout_field) return;
	const lonely = new Set(view.hotspots.filter((spot) => !spot.lines.length).map((spot) => spot.name));
	const grid = frm.fields_dict.hotspots.grid;
	(grid.grid_rows || []).forEach((row) => {
		row.wrapper.find(".data-row .col").css("background-color", lonely.has(row.doc.name) ? "var(--bg-red)" : "");
	});
	if (lonely.size) {
		frm.dashboard.add_comment(
			__("{0} of {1} callouts name no BOM line (red).", [lonely.size, view.hotspots.length]),
			"orange",
			true,
		);
	}
}

// ---- the hotspot editor ----

function editor_is_ready(frm) {
	return !frm.is_new() && Boolean(frm.doc.drawing && frm.doc.page_width && frm.doc.page_height);
}

function unmount_editor(frm) {
	if (frm.ev_editor) frm.ev_editor.viewer.destroy();
	frm.ev_editor = null;
}

// The editor takes the rows as they are now when something other than the editor changed them (a save gives the new rows
// names, an import gives other rows, the grid changes them), and the BOM lines of `callouts` when given. The rows the editor
// itself wrote are its spots already, so nothing is reset and its undo stays.
function sync_editor(frm, callouts) {
	const live = frm.ev_editor;
	if (!live) return;
	const rows = frm.doc.hotspots || [];
	const { spotsFromRows, planRows } = hub_erp.exploded_view.rows;
	const spots = live.editor.store.get();
	const plan = planRows(rows, live.rowOf, spots);
	const anchorsOf = new Map(spotsFromRows(rows).map((spot) => [spot.key, JSON.stringify(spot.anchors)]));
	const anchorsMoved = spots.some((spot) => {
		const name = live.rowOf.get(spot.key);
		return anchorsOf.has(name) && anchorsOf.get(name) !== JSON.stringify(spot.anchors);
	});
	if (plan.add.length || plan.update.length || plan.remove.length || anchorsMoved) {
		live.rowOf = new Map(rows.map((row) => [row.name, row.name]));
		live.editor.reset(spotsFromRows(rows), callouts);
	} else if (callouts) {
		live.editor.setCallouts(callouts);
	}
}

// How far the viewer turns the page to stand it upright, as the form has it now: the turn chosen here, else the one the last import
// found (the same rule as `get_view`, but for a turn that is not saved yet).
function form_turn(frm) {
	const chosen = frm.doc.turn;
	return Number(chosen === "" || chosen === null || chosen === undefined ? frm.doc.import_turn || 0 : chosen);
}

// Shows the editor for the record in the form, or keeps the one that shows it. A record the editor was not made for (another
// record, another drawing) gets a new one. For the same record the editor stays and takes the rows and BOM lines as they are now.
function show_editor(frm, view) {
	if (!editor_is_ready(frm)) return unmount_editor(frm);
	const field = frm.fields_dict.editor;
	const live = frm.ev_editor;
	const rows = frm.doc.hotspots || [];
	const { spotsFromRows } = hub_erp.exploded_view.rows;
	if (live && live.host.isConnected && live.name === frm.doc.name && live.drawing === frm.doc.drawing && live.size === `${frm.doc.page_width}x${frm.doc.page_height}` && live.turn === form_turn(frm)) {
		return sync_editor(frm, view.callouts);
	}
	unmount_editor(frm);
	const host = $('<div class="ev-host ev-host-form"></div>').get(0);
	field.$wrapper.empty().append(host);
	const state = {
		name: frm.doc.name,
		drawing: frm.doc.drawing,
		size: `${frm.doc.page_width}x${frm.doc.page_height}`,
		turn: form_turn(frm),
		host,
		rowOf: new Map(rows.map((row) => [row.name, row.name])),
	};
	const spots = spotsFromRows(rows);
	state.editor = hub_erp.exploded_view.createEditor({
		spots,
		callouts: view.callouts,
		onChange: (next) => apply_spots(frm, state, next),
		save: () => frm.save(),
	});
	frm.ev_editor = state;
	state.viewer = hub_erp.exploded_view.mount(host, {
		view: { ...view, turn: state.turn, hotspots: hub_erp.exploded_view.rows.viewRows(spots, view.callouts) },
		edit: state.editor,
		translate: __,
		locale: frappe.boot.lang,
	});
	state.viewer.whenReady.catch(() => {});
}

// Makes the rows of the Hotspots table the spots the editor holds: removes, changes and adds rows, puts them in the order of
// the spots and renumbers them, and marks the form as changed.
function apply_spots(frm, state, spots) {
	const { planRows } = hub_erp.exploded_view.rows;
	const rows = frm.doc.hotspots || [];
	const plan = planRows(rows, state.rowOf, spots);
	for (const name of plan.remove) frappe.model.clear_doc(HOTSPOT, name);
	for (const { name, fields } of plan.update) frappe.model.set_value(HOTSPOT, name, fields);
	for (const { key, fields } of plan.add) {
		const row = frappe.model.add_child(frm.doc, HOTSPOT, "hotspots");
		state.rowOf.set(key, row.name);
		frappe.model.set_value(HOTSPOT, row.name, fields);
	}
	const place = new Map(plan.order.map((key, i) => [state.rowOf.get(key), i]));
	frm.doc.hotspots.sort((a, b) => place.get(a.name) - place.get(b.name));
	frm.doc.hotspots.forEach((row, i) => {
		row.idx = i + 1;
	});
	frm.dirty();
	frm.refresh_field("hotspots");
}
