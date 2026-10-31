// License: MIT
// What the user picked on an explorer's grid: a Map by a key of the picked thing (an item code, a supplier). The Map is
// the truth: the grid's tick boxes only show it and the Picked tray edits it. A thing is picked once, whichever row it was
// ticked on, and every row of it shows the tick. Rows come and go as the user scrolls, sorts and refreshes; the picks do
// not, because they are not in the rows. No Vue here, so the rules can be tested without a browser.

// `rule` says what is picked from a row: `keyOf(row)` its key, `makePick(row, parent)` what the Map holds, and `single`
// whether a new pick takes the place of the one before (a picker of one thing).

// TanStack Table's `rowSelection` ({row key: true}) for the rows on screen: a row is ticked when its thing is picked.
// `entries` are `{key, row, parent}`; an entry with no row (a "Loading..." line) is never ticked.
export function selectionOf(picks, entries, keyOf) {
	const selection = {};
	for (const entry of entries) {
		if (entry.row && picks.has(keyOf(entry.row))) selection[entry.key] = true;
	}
	return selection;
}

// Applies a change of `rowSelection` (what TanStack's `onRowSelectionChange` computed) to the picks. Only the rows
// whose tick changed are looked at, and a row that is gone from `entries` changes nothing: a row scrolled out of the
// loaded list keeps its tick. Returns the keys that were added and removed, and `rows`, the grid rows that were ticked
// to add them.
export function applySelection(picks, entries, before, after, rule) {
	const added = [];
	const removed = [];
	const rows = [];
	for (const entry of entries) {
		if (!entry.row) continue;
		const was = !!before[entry.key];
		const now = !!after[entry.key];
		if (was === now) continue;
		const key = rule.keyOf(entry.row);
		if (now && !picks.has(key)) {
			if (rule.single) {
				removed.push(...picks.keys());
				picks.clear();
			}
			picks.set(key, rule.makePick(entry.row, entry.parent));
			added.push(key);
			rows.push(entry.row);
		}
		if (!now && picks.delete(key)) removed.push(key);
	}
	return { added, removed, rows };
}

// The Picked tray (PickedTray.vue): the bar's height, and the sheet's height when it first opens and its least. The sheet
// is never taller than 60% of the window, so the grid keeps some rows.
export const BAR_PX = 46;
export const SHEET_START_PX = 280;
const SHEET_MIN_PX = 120;
const SHEET_MAX_SHARE = 0.6;

export function sheetHeightAt(height, windowHeight) {
	return Math.round(Math.min(Math.max(height, SHEET_MIN_PX), Math.max(SHEET_MIN_PX, windowHeight * SHEET_MAX_SHARE)));
}

// What the tray takes under the grid: nothing with no picks, the bar, and the sheet when it is open. The explorer makes
// its grid shorter by as much (`--pe-tray-space`), so the bar stays on screen.
export function traySpace(store) {
	if (!store.picks.size) return 0;
	return BAR_PX + (store.sheetOpen ? store.sheetHeight : 0);
}
