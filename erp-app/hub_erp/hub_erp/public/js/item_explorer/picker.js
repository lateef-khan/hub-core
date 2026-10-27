// License: MIT
// The Item Explorer in a dialog, the item picker of a case and of a Warranty Claim: the rules of what it opens with and what
// it says about the picked lines. No DOM and no Vue here, so the rules can be tested without a browser.
import { fill } from "./picks.js";

export const VIEW_LIST = "List";
export const VIEW_DRAWING = "List + Drawing";

// The view the picker opens with: the drawing when the model has one (`views`: the answer of `drawings_for_bom`), unless
// the user last chose the list. A user who never chose gets the drawing.
export function startView(views, saved) {
	return views.length && saved !== VIEW_LIST ? VIEW_DRAWING : VIEW_LIST;
}

// The picks the server prices: the ones with a quantity above 0.
export function quotable(picks) {
	return picks.filter((pick) => pick.qty > 0);
}

// What the server takes of a pick.
export function linesOf(picks) {
	return picks.map(({ item_code, qty }) => ({ item_code, qty }));
}

// The server's quote (`send_items.quote`) as the tray reads it: `{currency, lines: {item code: line}}`.
export function quoteOf(answer) {
	return { currency: answer.currency, lines: Object.fromEntries(answer.lines.map((line) => [line.item_code, line])) };
}

// What the tray says under a picked item: "covered · $0.00" or "charged · $12.00". `money` formats an amount.
export function lineText(line, money, translate = fill) {
	return translate(line.covered ? "covered · {0}" : "charged · {0}", [money(line.amount)]);
}

// The dialog's line under the grid: what the warranty pays and what the customer pays.
export function totalsText(answer, money, translate = fill) {
	return translate("Warranty cost {0} · Customer pays {1}", [money(answer.warranty_cost), money(answer.customer_pays)]);
}
