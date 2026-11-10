// License: MIT
// The shop's scrolling product list (hub_erp/public/js/shop_grid/ShopGrid.vue), as the shop script mounts it into Webshop's
// grid area. It is tested here because this package has Vue and its test tools. jsdom lays nothing out, so each test gives
// the window its height and every row its height.
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ShopGrid from "../../../hub_erp/public/js/shop_grid/ShopGrid.vue";

const ROW = 100;
const SCREEN = 300;
const PAGE = 24;

const part = (n) => ({ item_code: `P-${n}`, web_item_name: `Part ${n}` });
const parts = (count, from = 1) => Array.from({ length: count }, (_, index) => part(from + index));

// A card as the shop script draws it with Webshop's own methods: only what the test reads.
const render = (item, view) => (view === "list" ? `<div class="list-row" data-code="${item.item_code}">${item.web_item_name}</div>` : `<div class="item-card" data-code="${item.item_code}">${item.web_item_name}</div>`);

const labels = {
	count: (total) => (total === 1 ? "1 part" : `${total} parts`),
	failed: "Could not load more parts",
	retry: "Try again",
	previous: "Previous parts",
	next: "Next parts",
	pages: "Pages",
};

function mountGrid({ first = {}, fetchPage = async () => ({ items: [], total: null }), ...props } = {}) {
	const page = { items: parts(PAGE), start: 0, pageLength: PAGE, total: 100, ...first };
	const host = document.body.appendChild(document.createElement("div"));

	return mount(ShopGrid, {
		props: { first: page, fetchPage, render, labels, view: "grid", rowHeight: ROW, hrefFor: (start) => `/all-products?start=${start}`, storageKey: () => "grid:test", ...props },
		attachTo: host,
	});
}

function scrollWindowTo(top) {
	window.scrollY = top;
	window.dispatchEvent(new Event("scroll"));
}

const codes = (wrapper) => wrapper.findAll("[data-code]").map((card) => card.attributes("data-code"));

beforeEach(() => {
	window.innerHeight = SCREEN;
	Object.defineProperty(window, "scrollY", { value: 0, writable: true, configurable: true });
	window.matchMedia = vi.fn(() => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
	window.scrollTo = vi.fn();
	// The list measures a row it has drawn by its offset height; the list's own place is its bounding box.
	const isRow = (element) => element.dataset && element.dataset.index !== undefined;
	vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(function () {
		return isRow(this) ? ROW : 0;
	});
	vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
		return { top: -window.scrollY, height: isRow(this) ? ROW : 0 };
	});
});

afterEach(() => {
	vi.restoreAllMocks();
	delete window.scrollY;
	document.body.innerHTML = "";
});

describe("drawing", () => {
	it("draws the parts of the first page in rows of 3, and shows how many parts the whole search has", async () => {
		const wrapper = mountGrid({ first: { items: parts(6), total: 6 } });
		await flushPromises();

		expect(codes(wrapper)).toEqual(["P-1", "P-2", "P-3", "P-4", "P-5", "P-6"]);
		expect(wrapper.findAll(".shop-grid-row").map((row) => row.findAll("[data-code]").length)).toEqual([3, 3]);
		expect(wrapper.get(".shop-grid-count").text()).toBe("6 parts");
	});

	it("draws two parts a row on a phone", async () => {
		window.matchMedia = vi.fn(() => ({ matches: true, addEventListener() {}, removeEventListener() {} }));
		const wrapper = mountGrid({ first: { items: parts(6), total: 6 } });
		await flushPromises();

		expect(wrapper.findAll(".shop-grid-row").map((row) => row.findAll("[data-code]").length)).toEqual([2, 2, 2]);
	});

	it("draws one part a row in the list view, as Webshop's list rows", async () => {
		const wrapper = mountGrid({ first: { items: parts(3), total: 3 }, view: "list" });
		await flushPromises();

		expect(wrapper.findAll(".shop-grid-row").map((row) => row.findAll(".list-row").length)).toEqual([1, 1, 1]);
		expect(wrapper.find(".item-card").exists()).toBe(false);
	});

	it("switches between the grid and the list without asking the server again", async () => {
		const fetchPage = vi.fn();
		const wrapper = mountGrid({ first: { items: parts(6), total: 6 }, fetchPage });
		await flushPromises();

		await wrapper.setProps({ view: "list" });
		await flushPromises();

		expect(wrapper.findAll(".list-row")).toHaveLength(6);
		expect(fetchPage).not.toHaveBeenCalled();
	});

	it("draws only the rows near the screen out of 300 parts, at the place the user scrolled to", async () => {
		const wrapper = mountGrid({ first: { items: parts(300), total: 300 } });
		await flushPromises();
		// 100 rows. 3 fit the screen; 3 more are drawn past its end.
		expect(codes(wrapper)).toHaveLength(18);

		scrollWindowTo(50 * ROW);
		await flushPromises();

		// Row 50 is at the top: 3 rows fit the screen, and 3 more are drawn before and after.
		expect(codes(wrapper)[0]).toBe("P-142");
		expect(codes(wrapper)).toHaveLength(27);
	});
});

describe("loading more", () => {
	it("asks for the next page when the user comes near the end of what is loaded, and adds its parts", async () => {
		const fetchPage = vi.fn(async (start) => ({ items: parts(PAGE, start + 1), total: 100 }));
		const wrapper = mountGrid({ first: { items: parts(PAGE), total: 100 }, fetchPage });
		await flushPromises();
		// 24 parts in 8 rows end well within the lookahead of the shared list, so the next page is asked for at once.
		expect(fetchPage).toHaveBeenCalledWith(PAGE);
		await flushPromises();

		scrollWindowTo(8 * ROW);
		await flushPromises();

		expect(wrapper.vm.loadedCount).toBeGreaterThanOrEqual(2 * PAGE);
		expect(codes(wrapper)).toContain("P-25");
	});

	it("shows a loading row after the last part while there is a next page, and none at the end", async () => {
		let finish;
		const fetchPage = vi.fn(() => new Promise((resolve) => (finish = resolve)));
		const wrapper = mountGrid({ first: { items: parts(6), pageLength: 6, total: 12 }, fetchPage });
		await flushPromises();
		expect(wrapper.find(".shop-grid-loading").exists()).toBe(true);

		finish({ items: parts(6, 7), total: 12 });
		await flushPromises();

		expect(codes(wrapper)).toHaveLength(12);
		expect(wrapper.find(".shop-grid-loading").exists()).toBe(false);
	});

	it("does not add a part that two pages both hold", async () => {
		const fetchPage = vi.fn(async () => ({ items: [part(6), part(7)], total: 7 }));
		const wrapper = mountGrid({ first: { items: parts(6), pageLength: 6, total: 7 }, fetchPage });
		await flushPromises();

		expect(codes(wrapper)).toEqual(["P-1", "P-2", "P-3", "P-4", "P-5", "P-6", "P-7"]);
	});

	it("says it could not load more, asks again only when the user presses Try again", async () => {
		const fetchPage = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue({ items: parts(6, 7), total: 12 });
		const wrapper = mountGrid({ first: { items: parts(6), pageLength: 6, total: 12 }, fetchPage });
		await flushPromises();

		expect(wrapper.get(".shop-grid-failed").text()).toContain("Could not load more parts");
		expect(fetchPage).toHaveBeenCalledTimes(1);

		await wrapper.get(".shop-grid-failed button").trigger("click");
		await flushPromises();

		expect(fetchPage).toHaveBeenCalledTimes(2);
		expect(codes(wrapper)).toHaveLength(12);
		expect(wrapper.find(".shop-grid-failed").exists()).toBe(false);
	});

	it("stops asking when a page comes back with no parts", async () => {
		const fetchPage = vi.fn(async () => ({ items: [], total: 12 }));
		const wrapper = mountGrid({ first: { items: parts(6), pageLength: 6, total: 12 }, fetchPage });
		await flushPromises();
		scrollWindowTo(10);
		await flushPromises();

		expect(fetchPage).toHaveBeenCalledTimes(1);
		expect(wrapper.find(".shop-grid-loading").exists()).toBe(false);
	});
});

describe("the address", () => {
	it("tells the page the top of the list is on, so the address can follow", async () => {
		const wrapper = mountGrid({ first: { items: parts(96), start: 48, total: 400 } });
		await flushPromises();
		expect(wrapper.emitted("start")).toBeUndefined();

		// 8 rows hold the 24 parts of one page. Row 9 (index 8) is the first of the second page.
		scrollWindowTo(8 * ROW + 10);
		await flushPromises();
		expect(wrapper.emitted("start").at(-1)).toEqual([72]);

		scrollWindowTo(0);
		await flushPromises();
		expect(wrapper.emitted("start").at(-1)).toEqual([48]);
	});

	it("links to the pages before and after as real links with the address of each", async () => {
		const wrapper = mountGrid({ first: { items: parts(PAGE, 49), start: 48, total: 400 } });
		await flushPromises();

		const links = wrapper.findAll("nav a").map((link) => [link.attributes("rel"), link.attributes("href"), link.text()]);
		expect(links).toEqual([
			["prev", "/all-products?start=24", "Previous parts"],
			["next", "/all-products?start=72", "Next parts"],
		]);
		expect(wrapper.get(".shop-grid-previous").attributes("href")).toBe("/all-products?start=24");
	});

	it("has no link to a page before the first, nor to one after the last", async () => {
		const wrapper = mountGrid({ first: { items: parts(10), start: 0, total: 10 } });
		await flushPromises();

		expect(wrapper.find("nav a").exists()).toBe(false);
		expect(wrapper.find(".shop-grid-previous").exists()).toBe(false);
	});

	it("keeps the link above the list away while the visitor scrolls past the first page, so the cards do not move", async () => {
		const wrapper = mountGrid({ first: { items: parts(72), start: 0, total: 400 } });
		await flushPromises();

		scrollWindowTo(8 * ROW + 10);
		await flushPromises();

		expect(wrapper.find(".shop-grid-previous").exists()).toBe(false);
		expect(wrapper.get("nav a[rel=prev]").attributes("href")).toBe("/all-products?start=0");
	});
});

describe("coming back", () => {
	it("keeps the loaded parts and the place under the address when the page is left", async () => {
		const storage = window.sessionStorage;
		storage.clear();
		const wrapper = mountGrid({ first: { items: parts(PAGE), total: 100 }, fetchPage: async (start) => ({ items: parts(PAGE, start + 1), total: 100 }), storage });
		await flushPromises();
		scrollWindowTo(250);
		await flushPromises();
		// jsdom lays nothing out: the row at the top of the screen sits 50 pixels above it.
		vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
			return { top: this.dataset && this.dataset.index === "2" ? -50 : 0, height: this.dataset && this.dataset.index !== undefined ? ROW : 0 };
		});

		window.dispatchEvent(new Event("pagehide"));

		const saved = JSON.parse(storage.getItem("grid:test"));
		expect(saved.items.length).toBeGreaterThanOrEqual(PAGE);
		expect(saved.items[0].item_code).toBe("P-1");
		// 250 pixels down is in row 2 (100 high), 50 pixels into it; 3 parts a row.
		expect(saved.anchor).toEqual({ item: 6, offset: 50 });
		wrapper.unmount();
	});

	it("puts them back, and scrolls to the same place, when the visitor comes back to that address", async () => {
		const storage = window.sessionStorage;
		storage.setItem("grid:test", JSON.stringify({ listStart: 0, items: parts(72), nextStart: 72, total: 100, anchor: { item: 60, offset: 40 }, rowSize: ROW }));
		const fetchPage = vi.fn(async () => ({ items: [], total: 100 }));
		const wrapper = mountGrid({ first: { items: parts(PAGE), total: 100 }, fetchPage, storage, restore: true });
		await flushPromises();

		// Part 60 is in row 20 (3 a row, 100 pixels high), and it was 40 pixels off the top of the screen.
		expect(window.scrollTo).toHaveBeenCalledWith(0, 20 * ROW + 40);
		expect(wrapper.vm.loadedCount).toBe(72);
		wrapper.unmount();
		storage.clear();
	});

	it("starts from the page the address names when the visitor did not come back to it", async () => {
		const storage = window.sessionStorage;
		storage.setItem("grid:test", JSON.stringify({ listStart: 0, items: parts(72), nextStart: 72, total: 100, anchor: { item: 60, offset: 40 }, rowSize: ROW }));
		const wrapper = mountGrid({ first: { items: parts(PAGE), total: 100 }, fetchPage: async () => ({ items: [], total: 100 }), storage, restore: false });
		await flushPromises();

		expect(window.scrollTo).not.toHaveBeenCalledWith(0, expect.anything());
		expect(wrapper.vm.loadedCount).toBe(PAGE);
		wrapper.unmount();
		storage.clear();
	});
});

describe("a part changed on the page", () => {
	it("draws the part as changed when its row is drawn again after the user scrolled away", async () => {
		const wrapper = mountGrid({ first: { items: parts(300), total: 300 } });
		await flushPromises();
		const seen = [];
		const rendering = (item, view) => {
			seen.push(item.in_cart ? item.item_code : null);
			return render(item, view);
		};
		await wrapper.setProps({ render: rendering });
		wrapper.vm.patchItem("P-1", { in_cart: 1 });
		await flushPromises();

		expect(seen).toContain("P-1");
	});

	it("finds the part by its item code when Webshop's row names the Website Item", async () => {
		const named = parts(6).map((item, index) => ({ ...item, name: `WEB-ITM-000${index + 1}` }));
		const wrapper = mountGrid({ first: { items: named, total: 6 } });
		await flushPromises();
		const seen = [];
		const rendering = (item, view) => {
			seen.push(item.in_cart ? item.item_code : null);
			return render(item, view);
		};
		await wrapper.setProps({ render: rendering });

		wrapper.vm.patchItem("P-2", { in_cart: 1 });
		await flushPromises();

		expect(seen).toContain("P-2");
	});
});
