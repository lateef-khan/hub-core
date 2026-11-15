// License: MIT
// When a part is short, the grid and the Picked tray point to an alternative that has stock, so the order does not go on
// backorder. Available is Stock - Reserved, in the grid's warehouse. A row's `alternatives_in_stock` (from the server)
// are the part's alternatives as ERPNext's Item Alternative gives them, with Available above 0, the most first. Nothing
// here swaps a part: the user does. No Vue here, so the rules can be tested without a browser.
import { fill, firstQty } from "./picks.js";

// The alternative to point to, or null: the one with the most in `stockUom` first, as Item Alternative has no
// conversion between UOMs; else the one with the most in another UOM.
function bestAlternative(alternatives, stockUom) {
	return alternatives.find((alternative) => alternative.stock_uom === stockUom) || alternatives[0] || null;
}

// The hint of a grid row, or null: the part has less than its line needs (1 with no line) and an alternative has stock.
export function rowHint(row) {
	const best = bestAlternative(row.alternatives_in_stock || [], row.stock_uom);
	if (row.kind === "alternative" || !best || !(row.available < firstQty(row))) return null;
	return { alternative: best, available: Math.max(row.available, 0) };
}

export function rowHintText(hint, translate = fill) {
	return hint.available > 0 ? translate("Only {0} available: use alt", [hint.available]) : translate("Out of stock: use alt");
}

// The hint under a pick that its part's stock cannot fill, or null. `kind`: `swap` (an alternative has the whole
// quantity), `partial` (the one with the most has some of it), `uom` (only alternatives stocked in another UOM have
// stock, and Item Alternative has no conversion, so their stock cannot be held against the quantity) or `short` (none
// has any). An alternative that is picked already is not offered.
export function pickHint(pick, picks) {
	if (pick.available === null || pick.available === undefined || !(pick.qty > 0) || pick.available >= pick.qty) {
		return null;
	}
	const available = Math.max(pick.available, 0);
	const open = (pick.alternatives || []).filter((alternative) => !picks.has(alternative.item_code));
	const best = bestAlternative(open, pick.stock_uom);
	return { kind: hintKind(best, pick), alternative: best, available, backorder: pick.qty - available };
}

function hintKind(best, pick) {
	if (!best) return "short";
	if (best.stock_uom !== pick.stock_uom) return "uom";
	return best.available >= pick.qty ? "swap" : "partial";
}

// The hint's line, and the backorder it leaves (blank when a swap avoids it).
export function pickHintText(hint, qty, translate = fill) {
	const stock = hint.available > 0 ? translate("Only {0} available", [hint.available]) : translate("Out of stock");
	if (hint.kind === "swap") {
		return {
			text: translate("{0}: alt {1} has {2} available.", [stock, hint.alternative.item_code, hint.alternative.available]),
			backorder: "",
		};
	}
	const backorder = translate("Backorder: {0}", [hint.backorder]);
	if (hint.kind === "uom") {
		const { item_code, available, stock_uom } = hint.alternative;
		return { text: translate("{0}: alt {1} has {2} {3} available.", [stock, item_code, available, stock_uom]), backorder };
	}
	if (hint.kind === "partial") {
		const text = translate("{0}: alt {1} has only {2} of {3}.", [stock, hint.alternative.item_code, hint.alternative.available, qty]);
		return { text, backorder };
	}
	return { text: translate("{0}. No alternative in stock.", [stock]), backorder };
}

// For the bar's chips: the picks an alternative can help, and the ones that go on backorder with no help.
export function hintCounts(picks) {
	const counts = { alternative: 0, backorder: 0 };
	for (const pick of picks.values()) {
		const hint = pickHint(pick, picks);
		if (hint) counts[hint.kind === "short" ? "backorder" : "alternative"]++;
	}
	return counts;
}
