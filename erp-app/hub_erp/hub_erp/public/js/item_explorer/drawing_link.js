// License: MIT
// How the Drawing pane joins the drawing to the grid. A callout names BOM lines (the view's `lines`, each with the name of
// its BOM Item row), and a grid row of a BOM carries the name of its BOM Item row (`bom_item`), so the two meet on that
// name. No DOM and no Vue here, so the rules can be tested without a browser.
import { addPick } from "./picks.js";

// Fills {0}, {1}... as Desk's `__` does.
const fill = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, index) => args[index]);

/** `{byLine, byCallout}` for a view (the answer of `get_view`): `byLine` maps the name of a BOM Item row to the callout
 * number that names it; `byCallout` maps a callout number to the names of its BOM Item rows. */
export function lineIndex(view) {
	const byLine = new Map();
	const byCallout = new Map();
	for (const hotspot of view.hotspots || []) {
		const callout = String(hotspot.callout_number).trim();
		for (const line of hotspot.lines || []) {
			if (!byLine.has(line.name)) byLine.set(line.name, callout);
			if (!byCallout.has(callout)) byCallout.set(callout, new Set());
			byCallout.get(callout).add(line.name);
		}
	}
	return { byLine, byCallout: new Map([...byCallout].map(([callout, names]) => [callout, [...names]])) };
}

/** The callout number of a grid row, or null when the drawing has none for it. A row is the line of a BOM Item row; an
 * Item listed on its own, an alternative, and a line of a sub-BOM have no callout of this drawing. */
export function calloutOfRow(index, row) {
	return (row && index.byLine.get(row.bom_item)) ?? null;
}

/** The position in `entries` (the grid's rows, each `{row}` or a loading mark) of the first row that is one of the BOM
 * Item rows `bomItems`, or -1. */
export function focusIndex(entries, bomItems) {
	const wanted = new Set(bomItems);
	return entries.findIndex((entry) => entry.row && wanted.has(entry.row.bom_item));
}

/** The grid row (as `picks.makePick` reads it) for a BOM line of the view. The quantity is the line's, in the part's
 * stock UOM, as the grid's own row would give. */
export function rowOfLine(view, line) {
	return {
		item_code: line.item_code,
		item_name: line.item_name || "",
		stock_qty: line.stock_qty,
		stock_uom: line.stock_uom || "",
		line_bom: view.bom || "",
		kind: "line",
	};
}

/**
 * The join between the viewer and the grid's `store` (the shared object of the page and the grid). It reads and writes
 * these store keys: `focus` (`{id, callout, bomItems, scroll}`, the rows to highlight; null for none), `focusFound`
 * (the grid sets true when it shows one of them, false when it has all its rows and shows none), `onPick(rows)` (the grid
 * calls it with the rows the user just ticked), and `picks` (the Picked tray's Map).
 * `onNote(text)` is called with a line for the pane to show ("" for none). Returns:
 * - `viewerOptions`: `onSelect` and `lineAction`, for `mountViewer`;
 * - `bind(viewer)`: the mounted viewer, which a ticked row flies;
 * - `ticked(rows)`: for `store.onPick`; flies to the callout of the last ticked row that has one, and returns it;
 * - `foundChanged(found)`: for a watch of `store.focusFound`.
 */
export function createLink({ view, store, translate = fill, onNote = () => {} }) {
	const index = lineIndex(view);
	let viewer = null;
	let fromGrid = false;
	let ids = 0;

	const link = {
		bind(mounted) {
			viewer = mounted;
		},
		ticked(rows) {
			for (const row of [...rows].reverse()) {
				const callout = calloutOfRow(index, row);
				if (callout === null) continue;
				onNote("");
				// The row is on screen already: the grid highlights it but does not scroll to it.
				fromGrid = true;
				try {
					viewer.select(callout);
				} finally {
					fromGrid = false;
				}
				return callout;
			}
			const last = rows[rows.length - 1];
			if (last) onNote(translate("{0} has no callout on this drawing.", [last.item_code]));
			return null;
		},
		foundChanged(found) {
			if (found === false && store.focus) {
				onNote(translate("The list does not show the part of callout {0}. A filter may hide it.", [store.focus.callout]));
			}
		},
		viewerOptions: {
			onSelect(callout) {
				onNote("");
				store.focusFound = null;
				store.focus =
					callout === null || callout === undefined
						? null
						: { id: ++ids, callout, bomItems: index.byCallout.get(String(callout)) || [], scroll: !fromGrid };
			},
			lineAction: {
				label: translate("Add to Picked"),
				doneLabel: translate("Picked"),
				isDone: (line) => store.picks.has(line.item_code),
				run: (line) => addPick(store.picks, { row: rowOfLine(view, line), parent: null }),
			},
		},
	};
	return link;
}
