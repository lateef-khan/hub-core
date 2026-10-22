// License: MIT
// The parts the user has picked, a Map by item code. The Map is the truth: the grid's tick boxes only show it and the
// Picked tray edits it. A part is picked once, whichever row it was ticked on, and every row of that part shows the
// tick. Rows come and go as the user scrolls, sorts and refreshes; the picks do not, because they are not in the rows.
// No Vue here, so the rules can be tested without a browser. The component passes a reactive Map.

// The quantity a part is first picked with: the BOM quantity, in the part's stock UOM (the tray's UOM). An
// alternative takes the quantity of the line it replaces. A part with no BOM line starts at 1.
export function firstQty(row, parent) {
	for (const source of [row, parent]) {
		const qty = Number(source && source.stock_qty);
		if (qty > 0) return qty;
	}
	return 1;
}

// `row` is a row of the grid; `parent` is the row it opened under, if it has one.
export function makePick(row, parent) {
	return {
		item_code: row.item_code,
		item_name: row.item_name || "",
		qty: firstQty(row, parent),
		stock_uom: row.stock_uom || "",
		// Shown in the tray. Not written into the order: ERPNext's item tables have no place for it.
		source: {
			bom: row.line_bom || "",
			alternative_of: row.kind === "alternative" && parent ? parent.item_code : "",
		},
	};
}

// Adds the part of `entry` ({row, parent}) when it is not picked yet. Returns whether it was added.
export function addPick(picks, entry) {
	if (picks.has(entry.row.item_code)) return false;
	picks.set(entry.row.item_code, makePick(entry.row, entry.parent));
	return true;
}

export function removePick(picks, itemCode) {
	return picks.delete(itemCode);
}

export function setQty(picks, itemCode, qty) {
	const pick = picks.get(itemCode);
	if (pick) pick.qty = qty;
}

// The picks (a list) whose quantity is not more than 0: the order buttons refuse them.
export function invalidPicks(picks) {
	return picks.filter((pick) => !(pick.qty > 0));
}

// TanStack Table's `rowSelection` ({row key: true}) for the rows on screen: a row is ticked when its part is picked.
export function selectionOf(picks, entries) {
	const selection = {};
	for (const entry of entries) {
		if (entry.row && picks.has(entry.row.item_code)) selection[entry.key] = true;
	}
	return selection;
}

// Applies a change of `rowSelection` (what TanStack's `onRowSelectionChange` computed) to the picks. Only the rows
// whose tick changed are looked at, and a row that is gone from `entries` changes nothing: a row scrolled out of the
// loaded list keeps its tick. Returns the item codes that were added and removed, and `rows`, the grid rows that were
// ticked to add them.
export function applySelection(picks, entries, before, after) {
	const added = [];
	const removed = [];
	const rows = [];
	for (const entry of entries) {
		if (!entry.row) continue;
		const was = !!before[entry.key];
		const now = !!after[entry.key];
		if (was === now) continue;
		if (now && addPick(picks, entry)) {
			added.push(entry.row.item_code);
			rows.push(entry.row);
		}
		if (!now && removePick(picks, entry.row.item_code)) removed.push(entry.row.item_code);
	}
	return { added, removed, rows };
}

// Fills {0}, {1}... as Desk's `__` does.
const fill = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, index) => args[index]);

// The tray's second line: where the part came from. `translate` is Desk's `__`.
export function sourceText(source, translate = fill) {
	if (!source) return "";
	if (source.alternative_of) return translate("alternative for {0}", [source.alternative_of]);
	return source.bom ? translate("from {0}", [source.bom]) : "";
}
