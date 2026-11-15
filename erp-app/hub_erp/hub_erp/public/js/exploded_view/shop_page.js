// License: MIT
// The shop's drawing page of a finished good (www/parts_diagram.html): the viewer with a buy panel in place of the Desk one. The
// panel asks Webshop's own price and stock for the lines of the picked callout (`part_offers`), and Add to cart is
// Webshop's own `update_cart`, so guest checkout (guest_checkout.js) works unchanged: a guest's first add reloads the
// page, and the address keeps the callout (`#37`), so the drawing comes back at it. On a phone the panel is a bottom
// sheet: the host has `ev-open` while a callout is picked (exploded_view.bundle.css).
import { h } from "./dom.js";
import { quantityText } from "./panel.js";
import { calloutFromHash, cartQuantity, hashFor, lineState } from "./shop_panel.js";
import { mountViewer } from "./viewer.js";

const OFFERS = "hub_erp.exploded_view.shop.part_offers";
// The stock pill's colour; any other stock (backorder) is blue.
const STOCK_COLOURS = { in: "green", out: "red" };

function row(label, value) {
	return h("div", { class: "ev-row" }, h("span", {}, label), h("span", {}, value));
}

/**
 * Mounts the page in `host`. `view` is `shop.shop_view`'s answer. `env`:
 * - `call(method, args)`: a promise of a whitelisted method's answer;
 * - `updateCart(opts)`: Webshop's `update_cart` (`{item_code, qty, btn, callback}`);
 * - `translate(text)`, `locale`;
 * - `location`, `history`, `window`: the page's (a test gives its own).
 * Returns the viewer (see `mountViewer`).
 */
export function mountShopPage(host, view, env) {
	const translate = env.translate || ((text) => text);
	const t = (text, ...values) => translate(text).replace(/\{(\d+)\}/g, (_m, i) => values[i] ?? "");
	const { location, history } = env;
	const lines = new Map();
	for (const spot of view.hotspots) for (const line of spot.lines) lines.set(line.item_code, line);

	// The panel's answer for some codes: `{code: {offer, settings, guest}}`. Only parts sold online are asked.
	function offers(codes) {
		const sold = codes.filter((code) => lines.get(code)?.route);
		const asked = sold.length ? env.call(OFFERS, { item_codes: JSON.stringify(sold) }) : Promise.resolve({});
		return asked.then((answer) =>
			Object.fromEntries(codes.map((code) => [code, { offer: answer?.parts?.[code], settings: answer?.settings || {}, guest: Boolean(answer?.guest) }]))
		);
	}

	const here = () => `${location.pathname}${location.search}${location.hash}`;
	const ask = () => h("a", { class: "btn btn-default btn-sm pd-ask", href: "/contact" }, t("Ask us about this part"));

	function lineView(line) {
		const live = h("span", { class: "indicator-pill gray ev-live" }, h("span", { class: "ev-spinner", "aria-hidden": "true" }), t("Loading"));
		const price = h("span", {}, "…");
		const inCart = h("div", { class: "pd-in-cart", hidden: true });
		const actions = h("div", { class: "pd-actions" });
		// "Added to your cart", which stays when the block is drawn again with the new quantity in the cart.
		const note = h("div", { class: "pd-note", role: "status" });
		const code = line.route ? h("a", { href: line.route }, line.item_code) : line.item_code;
		const node = h(
			"div",
			{ class: "pd-line" },
			live,
			h("div", { class: "ev-rows" }, row(t("Part code"), code), row(t("Quantity in the finished good"), `${quantityText(line.qty, env.locale)} ${line.uom || ""}`.trim()), row(t("Price"), price)),
			inCart,
			actions,
			note
		);

		function show(info) {
			const state = lineState(line, info?.offer, info?.settings, info?.guest);
			const settings = info?.settings || {};
			const stockText = {
				in: state.stock?.quantity ? t("In stock ({0})", state.stock.quantity) : t("In stock"),
				out: t("Out of stock"),
				backorder: t("Available on backorder"),
			};
			if (state.kind === "not-sold") {
				live.className = "indicator-pill gray ev-live";
				live.textContent = t("Not sold online");
			} else if (state.stock) {
				live.className = `indicator-pill ${STOCK_COLOURS[state.stock.kind] || "blue"} ev-live`;
				live.textContent = stockText[state.stock.kind];
			} else {
				live.remove();
			}
			if (state.price) price.replaceChildren(state.mrp ? h("s", { class: "text-muted pd-mrp" }, state.mrp) : "", " ", state.price);
			else if (state.kind === "not-sold" || state.action === "sign-in") price.textContent = "–";
			else price.textContent = t("Price on request");
			const cartQty = info?.offer?.in_cart || 0;
			inCart.hidden = !cartQty;
			inCart.textContent = cartQty ? t("In your cart: {0}", quantityText(cartQty, env.locale)) : "";
			actions.replaceChildren(...actionNodes(state, settings, info));
		}

		// The line asks its offer again, so the block shows the new quantity in the cart.
		function showAgain() {
			offers([line.item_code]).then((answer) => show(answer[line.item_code]), () => {});
		}

		function actionNodes(state, settings, info) {
			const addLabel = settings.enable_checkout === false ? t("Add to quote") : t("Add to cart");
			if (state.action === "out") return [h("button", { type: "button", class: "btn btn-primary btn-sm pd-add", disabled: true }, t("Out of stock"))];
			if (state.action === "sign-in") return [h("a", { class: "btn btn-primary btn-sm pd-sign-in", href: `/login?redirect-to=${encodeURIComponent(here())}` }, t("Sign in to see the price"))];
			if (state.action !== "add") return [ask()];
			const quantity = h("input", { type: "number", class: "form-control form-control-sm pd-qty", min: "1", step: "1", value: "1", "aria-label": t("Quantity") });
			const button = h("button", { type: "button", class: "btn btn-primary btn-sm pd-add" }, addLabel);
			button.addEventListener("click", () => {
				button.disabled = true;
				note.textContent = "";
				const done = (result) => {
					button.disabled = false;
					if (result?.exc) return;
					note.replaceChildren(t("Added to your cart"), " · ", h("a", { href: "/cart" }, t("View cart")));
					showAgain();
				};
				Promise.resolve(env.updateCart({ item_code: line.item_code, qty: cartQuantity(info?.offer?.in_cart, quantity.value), callback: done })).catch(() => {
					button.disabled = false;
				});
			});
			return [h("div", { class: "pd-buy" }, quantity, button)];
		}

		return { node, show };
	}

	const viewer = mountViewer(host, {
		view,
		translate,
		locale: env.locale,
		callout: calloutFromHash(location.hash),
		itemUrl: (code) => lines.get(code)?.route || null,
		openLabel: `${t("Part details")} ›`,
		source: t("Drawing {0}", view.title || view.name),
		partInfo: offers,
		lineView,
		onSelect: (callout) => {
			host.classList.toggle("ev-open", callout !== null);
			history.replaceState(history.state, "", `${location.pathname}${location.search}${hashFor(callout)}`);
		},
	});
	// A link to another callout of this page (or back and forward) flies the drawing to it.
	env.window.addEventListener("hashchange", () => {
		const callout = calloutFromHash(location.hash);
		if (callout === null) viewer.reset();
		else if (callout !== viewer.selected()) viewer.select(callout);
	});
	return viewer;
}
