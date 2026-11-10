// License: MIT
// The shop's scrolling product list: a Vue app (the shared virtual list in its "window" mode) that the shop script
// (shop_finished_good_filter.js) mounts in Webshop's grid area. It is a bundle, loaded on every web page like the other
// `web_include_js` scripts; the script that mounts it does so only on a shop list with the finished good filter on.
// Vue is Frappe's own copy, found by the bundle build (see package.json).
import { createApp, h, reactive, ref } from "vue";
import ShopGrid from "./shop_grid/ShopGrid.vue";

frappe.provide("hub_erp.shop");

// `options` are the props of ShopGrid (first, fetchPage, render, view, labels, hrefFor, storageKey, restore) and `onStart`.
// Returns what the shop script needs afterwards: the view can change, a part can change, and the list can be taken away.
hub_erp.shop.grid = {
	mount(element, { onStart, ...options }) {
		const state = reactive({ view: options.view });
		const grid = ref(null);
		const app = createApp({ render: () => h(ShopGrid, { ...options, view: state.view, ref: grid, onStart }) });
		app.mount(element);

		return {
			setView(view) {
				state.view = view;
			},
			patchItem: (code, changes) => grid.value && grid.value.patchItem(code, changes),
			destroy: () => app.unmount(),
		};
	},
};
