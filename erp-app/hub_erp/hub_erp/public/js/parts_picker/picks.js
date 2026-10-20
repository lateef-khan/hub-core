// License: MIT
// The parts the user has picked, by item code. This list is the truth: the grid's tick boxes only show it, and the
// tray edits it. DataTable keeps a tick by row number, so a refresh would leave it on the wrong part.

export const PLACEHOLDER = "placeholder";

export class Picks {
	constructor() {
		this.map = new Map();
		this.listeners = [];
	}

	// fn({ type: "add" | "remove" | "qty" | "clear", item_code })
	on(fn) {
		this.listeners.push(fn);
	}

	emit(change) {
		this.listeners.forEach((fn) => fn(change));
	}

	get size() {
		return this.map.size;
	}

	has(item_code) {
		return this.map.has(item_code);
	}

	get(item_code) {
		return this.map.get(item_code);
	}

	list() {
		return [...this.map.values()];
	}

	// Adds a part that is not picked yet. A part is picked once, whichever row it was ticked on.
	add(pick) {
		if (this.map.has(pick.item_code)) return false;
		this.map.set(pick.item_code, { ...pick });
		this.emit({ type: "add", item_code: pick.item_code });
		return true;
	}

	remove(item_code) {
		if (!this.map.delete(item_code)) return false;
		this.emit({ type: "remove", item_code });
		return true;
	}

	set_qty(item_code, qty) {
		const pick = this.map.get(item_code);
		if (!pick) return;
		pick.qty = qty;
		this.emit({ type: "qty", item_code });
	}

	clear() {
		if (!this.map.size) return;
		this.map.clear();
		this.emit({ type: "clear" });
	}

	// The picks whose quantity is not more than 0.
	invalid() {
		return this.list().filter((pick) => !(pick.qty > 0));
	}
}

// The quantity a part is first picked with: the BOM quantity, in the part's stock UOM (the tray's UOM). An
// alternative takes the quantity of the line it replaces. A part with no BOM line starts at 1.
export function first_qty(row, parent) {
	for (const source of [row, parent]) {
		const qty = Number(source && source.stock_qty);
		if (qty > 0) return qty;
	}
	return 1;
}

// `row` is a row of the grid; `parent` is the row it sits under, if the grid has it.
export function make_pick(row, parent) {
	return {
		item_code: row.item_code,
		item_name: row.item_name || "",
		qty: first_qty(row, parent),
		stock_uom: row.stock_uom || "",
		// Shown in the tray. Not written into the order: ERPNext's item tables have no place for it.
		source: {
			bom: row.line_bom || "",
			bom_item: row.bom_item || "",
			alternative_of: row.kind === "alternative" && parent ? parent.item_code : "",
		},
	};
}
