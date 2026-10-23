import { describe, expect, it } from "vitest";
import { calloutFromHash, cartQuantity, hashFor, lineState } from "../shop_panel.js";

// Webshop Settings as the shop has them: prices and stock shown, items not in stock not sold.
const SHOP = { enabled: true, show_price: true, show_stock_availability: true, allow_items_not_in_stock: false, hide_price_for_guest: false };
const SOLD = { item_code: "WS300-17", route: "/lifting-motor-ls8rd" };
const offer = (values) => ({ price: "$ 76.92", mrp: null, in_stock: 1, on_backorder: false, stock_qty: 4, show_stock_qty: false, in_cart: 0, ...values });

describe("lineState: the buy panel follows Webshop's own rules", () => {
	it("in stock and priced: the price, In stock, and Add to cart", () => {
		expect(lineState(SOLD, offer(), SHOP)).toEqual({ kind: "sold", price: "$ 76.92", mrp: "", stock: { kind: "in", quantity: null }, action: "add" });
	});

	it("shows the stock count only when Webshop shows it", () => {
		expect(lineState(SOLD, offer({ show_stock_qty: true }), SHOP).stock).toEqual({ kind: "in", quantity: 4 });
	});

	it("out of stock: Out of stock, and the button is off", () => {
		const state = lineState(SOLD, offer({ in_stock: 0 }), SHOP);
		expect([state.stock.kind, state.action]).toEqual(["out", "out"]);
	});

	it("out of stock, but Webshop Settings allows items not in stock: Add to cart, as on the part page", () => {
		expect(lineState(SOLD, offer({ in_stock: 0 }), { ...SHOP, allow_items_not_in_stock: true }).action).toBe("add");
	});

	it("no price: no Add to cart, ask the shop", () => {
		const state = lineState(SOLD, offer({ price: null }), SHOP);
		expect([state.price, state.action]).toEqual(["", "ask"]);
	});

	it("price hidden for guests: a guest is asked to sign in, a customer sees the price", () => {
		const hidden = { ...SHOP, hide_price_for_guest: true };
		expect(lineState(SOLD, offer({ price: null }), hidden, true)).toMatchObject({ price: "", action: "sign-in" });
		expect(lineState(SOLD, offer(), hidden, false)).toMatchObject({ price: "$ 76.92", action: "add" });
	});

	it("a part with no published Website Item is not sold online", () => {
		expect(lineState({ item_code: "SHIM", route: "" }, undefined, SHOP)).toEqual({ kind: "not-sold", price: "", mrp: "", stock: null, action: "ask" });
	});

	it("on backorder: Available on backorder, and Add to cart only when items not in stock are allowed", () => {
		const state = lineState(SOLD, offer({ in_stock: undefined, on_backorder: true }), SHOP);
		expect([state.stock.kind, state.action]).toEqual(["backorder", "ask"]);
	});

	it("with stock not shown, Webshop sells a part only when items not in stock are allowed", () => {
		const hidden = { ...SHOP, show_stock_availability: false };
		expect(lineState(SOLD, offer({ in_stock: undefined }), hidden)).toMatchObject({ stock: null, action: "ask" });
		expect(lineState(SOLD, offer({ in_stock: undefined }), { ...hidden, allow_items_not_in_stock: true }).action).toBe("add");
	});

	it("with the cart off, or no answer, nothing is sold", () => {
		expect(lineState(SOLD, offer(), { ...SHOP, enabled: false }).action).toBe("ask");
		expect(lineState(SOLD, undefined, SHOP).action).toBe("ask");
	});

	it("keeps the list price beside a discounted price", () => {
		expect(lineState(SOLD, offer({ mrp: "$ 90.00" }), SHOP).mrp).toBe("$ 90.00");
	});
});

describe("cartQuantity", () => {
	it("adds the chosen quantity to what is in the cart, as Webshop's update_cart sets the quantity", () => {
		expect(cartQuantity(2, "3")).toBe(5);
		expect(cartQuantity(0, 1)).toBe(1);
	});

	it("adds at least one whole part", () => {
		expect(cartQuantity(0, "")).toBe(1);
		expect(cartQuantity(1, "0")).toBe(2);
		expect(cartQuantity(undefined, 2.7)).toBe(2);
	});
});

describe("the callout in the address", () => {
	it("reads #37 as callout 37, and nothing as none", () => {
		expect(calloutFromHash("#37")).toBe("37");
		expect(calloutFromHash("#11-3")).toBe("11-3");
		expect(calloutFromHash("")).toBe(null);
		expect(calloutFromHash("#")).toBe(null);
	});

	it("writes a callout and reads it back", () => {
		expect(hashFor("37")).toBe("#37");
		expect(calloutFromHash(hashFor("12 A"))).toBe("12 A");
		expect(hashFor(null)).toBe("");
	});
});
