// License: MIT
// The shop's drawing page of a finished good (www/parts_diagram.html, `/parts-diagram/<finished_good>`): the Exploded View viewer
// with a buy panel (public/js/exploded_view/shop_page.js). The page carries the view as JSON (`shop.shop_view`); the
// style is exploded_view.bundle.css.
import { mountShopPage } from "./exploded_view/shop_page.js";

frappe.ready(() => {
	const host = document.getElementById("parts-diagram");
	const data = document.getElementById("parts-diagram-view");
	if (!host || !data) return;
	const viewer = mountShopPage(host, JSON.parse(data.textContent), {
		call: (method, args) => frappe.call({ method, args }).then((r) => r.message),
		updateCart: (opts) => webshop.webshop.shopping_cart.update_cart(opts),
		translate: __,
		locale: frappe.boot?.lang,
		location: window.location,
		history: window.history,
		window,
	});
	viewer.whenReady.catch(() => {});
});
