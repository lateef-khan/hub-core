// License: MIT
// Compare mode: a BOM and a second BOM to compare it with. The server marks each line `added`, `removed` or
// `changed` (see `rows.build_compare`); these are the rules the grid draws it by. No Vue here, so they can be tested.

// The kinds of change, in the order the chips come. `colour` names Desk's colour for the chip and the row.
export const CHANGES = [
	{ kind: "added", sign: "+", colour: "green" },
	{ kind: "removed", sign: "−", colour: "red" },
	{ kind: "changed", sign: "~", colour: "yellow" },
];

// The stock columns of a removed line stay plain: the stock is still there.
export const STOCK_COLUMNS = ["stock", "reserved", "back_order", "available", "on_order"];

// The Change column: its value is the row's `change`, and it is only there in a compare.
export const CHANGE_COLUMN = "change";

// The server calls a BOM Item field by another name in the grid's columns: the sub-BOM is `bom_no` on the line.
export const FIELD_OF_COLUMN = { bom: "bom_no" };

// Whether the filters ask for a compare: a BOM, and another one to compare it with. `compare_with` alone is a plain list.
export function isComparing(filters) {
	return !!(filters && filters.bom && filters.compare_with);
}

// A chip for each kind of change, from the counts the server sends for all pages of a compare (`changes`).
export function changeChips(changes) {
	return CHANGES.map(({ kind, sign, colour }) => ({ kind, sign, colour, count: (changes && changes[kind]) || 0 }));
}

// The loaded entries of the kind the user picked with a chip. No kind: all of them. The grid asks for more pages
// while the kept entries do not fill the screen.
export function keepChange(entries, kind) {
	return kind ? entries.filter((entry) => entry.row && entry.row.change === kind) : entries;
}

// Whether every row of the picked kind is loaded, by the counts of all pages (`changes`): later pages hold none.
export function allOfKindLoaded(rows, kind, changes) {
	if (!kind || !changes) return false;
	return rows.filter((row) => row && row.change === kind).length >= (changes[kind] || 0);
}

// Whether this cell of a changed line changed: it then shows the old value and the new one.
export function isEdited(row, columnId) {
	return !!row && row.change === "changed" && !!row.previous && columnId in row.previous;
}

// Whether this cell of a removed line is struck through. The line is the older BOM's, so its stock is not struck,
// and the Change column keeps saying "removed" in plain text.
export function isStruck(row, columnId) {
	return !!row && row.change === "removed" && columnId !== CHANGE_COLUMN && !STOCK_COLUMNS.includes(columnId);
}

// The BOM Item fields that changed on a line, as the names of the fields (the server names a column by its
// field, except the sub-BOM, `bom`).
export function changedFields(row) {
	return Object.keys((row && row.previous) || {}).map((name) => FIELD_OF_COLUMN[name] || name);
}
