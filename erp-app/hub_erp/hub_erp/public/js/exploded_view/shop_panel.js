// License: MIT
// What the shop's buy panel says about one BOM line, from the answer of `hub_erp.exploded_view.shop.part_offers` (Webshop's
// own price and stock). Plain functions. The panel never sells what the part's own page would not: Add to cart shows when
// Webshop's item page would show it (a price, and the part in stock or Webshop Settings allowing parts not in stock).

/**
 * The state of a line's block: `{kind, price, mrp, stock, action}`.
 * - `kind`: "sold", or "not-sold" (the part has no published Website Item, so the shop has no page for it);
 * - `price`: Webshop's formatted price, or "" (none, hidden, or prices not shown);
 * - `stock`: `{kind: "in" | "out" | "backorder", quantity}`, or null when stock is not shown;
 * - `action`: "add" (Add to cart), "out" (a price but out of stock: the button is off), "sign-in" (the price is hidden
 *   from guests), or "ask" (no price: ask the shop about the part).
 * `offer` is the part's entry of `parts`, `settings` and `guest` are the answer's own. A line with no `route` is not sold.
 */
export function lineState(line, offer, settings = {}, guest = false) {
	if (!line.route) return { kind: "not-sold", price: "", mrp: "", stock: null, action: "ask" };
	if (!offer || !settings.enabled) return { kind: "sold", price: "", mrp: "", stock: null, action: "ask" };
	const priceHidden = Boolean(settings.show_price && guest && settings.hide_price_for_guest);
	const price = settings.show_price && !priceHidden ? offer.price || "" : "";
	const stock = settings.show_stock_availability ? stockOf(offer) : null;
	const action = actionOf(offer, settings, { price, priceHidden, stock });
	return { kind: "sold", price, mrp: price ? offer.mrp || "" : "", stock, action };
}

function stockOf(offer) {
	if (offer.on_backorder) return { kind: "backorder", quantity: null };
	if (offer.in_stock === 0 || offer.in_stock === false) return { kind: "out", quantity: null };
	if (offer.in_stock) return { kind: "in", quantity: offer.show_stock_qty && offer.stock_qty ? offer.stock_qty : null };
	return null;
}

function actionOf(offer, settings, { price, priceHidden, stock }) {
	if (price && (settings.allow_items_not_in_stock || offer.in_stock)) return "add";
	if (priceHidden) return "sign-in";
	if (price && stock?.kind === "out") return "out";
	return "ask";
}

/** The quantity to ask Webshop's `update_cart` for: it sets the part's quantity in the cart, so add what is there. */
export function cartQuantity(inCart, wanted) {
	const add = Math.max(1, Math.floor(Number(wanted) || 1));
	return (Number(inCart) || 0) + add;
}

/** The callout an address's `#` part names (`#37`), or null. */
export function calloutFromHash(hash) {
	const text = (hash || "").replace(/^#/, "");
	if (!text) return null;
	try {
		return decodeURIComponent(text).trim() || null;
	} catch {
		return text.trim() || null;
	}
}

/** The `#` part of the address for a callout (`#37`), or "" for none. */
export function hashFor(callout) {
	return callout === null || callout === undefined || callout === "" ? "" : `#${encodeURIComponent(callout)}`;
}
