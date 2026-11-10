// The list the explorers' grids and the Field Service lists share (hub_erp/public/js/virtual_list/VirtualList.vue), as a
// caller uses it. jsdom lays nothing out, so each test gives the scroll box its size and its place.
import { flushPromises, mount } from "@vue/test-utils";
import { h, nextTick } from "vue";
import { afterEach, describe, expect, it, vi } from "vitest";

import { VirtualList } from "../shared/virtual_list.js";

const ROW = 30;
const SCREEN = 300;

const numbered = (count) => Array.from({ length: count }, (_, index) => ({ key: `row-${index}`, text: `Row ${index}` }));

function mountList(props, { parent } = {}) {
	const slots = {
		default: ({ rows, totalSize }) =>
			h(
				"div",
				{ class: "body", style: { height: `${totalSize}px` } },
				rows.map((row) => h("div", { key: row.key, class: row.item ? "row" : "loading", style: { transform: `translateY(${row.start}px)` } }, row.item ? row.item.text : "Loading...")),
			),
		empty: () => h("p", { class: "empty" }, "Nothing here."),
	};
	const host = parent || document.body.appendChild(document.createElement("div"));

	return mount(VirtualList, { props: { itemKey: (item) => item.key, rowHeight: ROW, ...props }, slots, attachTo: host });
}

function scrollTo(element, top) {
	element.scrollTop = top;
	element.dispatchEvent(new Event("scroll"));
}

afterEach(() => {
	vi.restoreAllMocks();
	document.body.innerHTML = "";
});

function screenOf(size) {
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(size);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(400);
}

describe("drawing", () => {
	it("draws the rows on screen and a few past its edges, not the other thousands", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: numbered(5000), overscan: 3 });
		await flushPromises();

		const drawn = wrapper.findAll(".row").map((row) => row.text());
		expect(drawn[0]).toBe("Row 0");
		// 10 rows fit the screen; 3 more are drawn past its end.
		expect(drawn).toHaveLength(13);
		expect(wrapper.get(".body").attributes("style")).toContain(`height: ${5000 * ROW}px`);
	});

	it("draws the rows at the place the user scrolled to", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: numbered(5000), overscan: 0 });
		await flushPromises();

		scrollTo(wrapper.element, 3000);
		await flushPromises();

		const drawn = wrapper.findAll(".row").map((row) => row.text());
		expect(drawn[0]).toBe("Row 100");
		expect(wrapper.findAll(".row")[0].attributes("style")).toContain("translateY(3000px)");
	});

	it("shows the empty slot when there are no rows and no call is on its way", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: [] });
		await flushPromises();
		expect(wrapper.find(".empty").exists()).toBe(true);

		await wrapper.setProps({ busy: true });
		expect(wrapper.find(".empty").exists()).toBe(false);

		await wrapper.setProps({ busy: false, items: numbered(2) });
		expect(wrapper.find(".empty").exists()).toBe(false);
	});

	it("keeps a loading row after the last row while there is a next page", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: numbered(3), hasMore: true });
		await flushPromises();

		expect(wrapper.findAll(".row")).toHaveLength(3);
		expect(wrapper.findAll(".loading")).toHaveLength(1);

		await wrapper.setProps({ hasMore: false });
		expect(wrapper.find(".loading").exists()).toBe(false);
	});
});

describe("asking for the next page", () => {
	it("asks while the rows do not fill the screen yet", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: numbered(4), hasMore: true });
		await flushPromises();

		expect(wrapper.emitted("more")).toHaveLength(1);
	});

	it("waits until the user scrolls to the last 20 rows, then asks once", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: numbered(100), hasMore: true, overscan: 0 });
		await flushPromises();
		expect(wrapper.emitted("more")).toBeUndefined();

		scrollTo(wrapper.element, 40 * ROW);
		await flushPromises();
		expect(wrapper.emitted("more")).toBeUndefined();

		scrollTo(wrapper.element, 71 * ROW);
		await flushPromises();
		expect(wrapper.emitted("more")).toHaveLength(1);
	});

	it("does not ask while a call is on its way, nor on the last page", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: numbered(4), hasMore: true, busy: true });
		await flushPromises();
		expect(wrapper.emitted("more")).toBeUndefined();

		await wrapper.setProps({ busy: false, hasMore: false });
		expect(wrapper.emitted("more")).toBeUndefined();
	});

	it("asks again after a failed page only when the user scrolls", async () => {
		screenOf(SCREEN);
		const wrapper = mountList({ items: numbered(100), hasMore: true, overscan: 0 });
		await flushPromises();
		scrollTo(wrapper.element, 71 * ROW);
		await flushPromises();
		expect(wrapper.emitted("more")).toHaveLength(1);

		await wrapper.setProps({ busy: true });
		await wrapper.setProps({ busy: false, failed: true });
		await nextTick();
		expect(wrapper.emitted("more")).toHaveLength(1);

		scrollTo(wrapper.element, 75 * ROW);
		await flushPromises();
		expect(wrapper.emitted("more")).toHaveLength(2);
	});
});

describe("a list inside a page", () => {
	it("scrolls in the nearest element above it that scrolls up and down", async () => {
		screenOf(SCREEN);
		const shell = document.body.appendChild(document.createElement("div"));
		shell.style.overflowY = "auto";
		const wrapper = mountList({ items: numbered(5000), overscan: 0, scroll: "ancestor" }, { parent: shell });
		await flushPromises();

		scrollTo(shell, 3000);
		await flushPromises();

		expect(wrapper.findAll(".row")[0].text()).toBe("Row 100");
	});

	it("starts its rows where the list starts in the shell, not at the shell's top", async () => {
		screenOf(SCREEN);
		const shell = document.body.appendChild(document.createElement("div"));
		shell.style.overflowY = "auto";
		// The list starts 120 pixels below the top of the shell's content.
		vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function () {
			return { top: this === shell ? 0 : 120 };
		});
		const wrapper = mountList({ items: numbered(5000), overscan: 0, scroll: "ancestor" }, { parent: shell });
		await flushPromises();

		scrollTo(shell, 120 + 3000);
		await flushPromises();

		const first = wrapper.findAll(".row")[0];
		expect(first.text()).toBe("Row 100");
		expect(first.attributes("style")).toContain("translateY(3000px)");
	});
});

describe("a list in a page that scrolls the whole window", () => {
	// jsdom has a window with no layout: the test gives it a height and moves it.
	function windowOf(height) {
		window.innerHeight = height;
		Object.defineProperty(window, "scrollY", { value: 0, writable: true, configurable: true });
	}

	function scrollWindowTo(top) {
		window.scrollY = top;
		window.dispatchEvent(new Event("scroll"));
	}

	afterEach(() => {
		delete window.scrollY;
	});

	it("draws the rows on the window's screen and a few past its edges", async () => {
		windowOf(SCREEN);
		const wrapper = mountList({ items: numbered(5000), overscan: 3, scroll: "window" });
		await flushPromises();

		const drawn = wrapper.findAll(".row").map((row) => row.text());
		expect(drawn[0]).toBe("Row 0");
		expect(drawn).toHaveLength(13);
		expect(wrapper.get(".body").attributes("style")).toContain(`height: ${5000 * ROW}px`);
	});

	it("draws the rows at the place the window was scrolled to", async () => {
		windowOf(SCREEN);
		const wrapper = mountList({ items: numbered(5000), overscan: 0, scroll: "window" });
		await flushPromises();

		scrollWindowTo(3000);
		await flushPromises();

		const first = wrapper.findAll(".row")[0];
		expect(first.text()).toBe("Row 100");
		expect(first.attributes("style")).toContain("translateY(3000px)");
	});

	it("starts its rows where the list starts in the page, not at the top of the page", async () => {
		windowOf(SCREEN);
		// The list starts 120 pixels below the top of the page.
		vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(() => ({ top: 120 - window.scrollY }));
		const wrapper = mountList({ items: numbered(5000), overscan: 0, scroll: "window" });
		await flushPromises();

		scrollWindowTo(120 + 3000);
		await flushPromises();

		const first = wrapper.findAll(".row")[0];
		expect(first.text()).toBe("Row 100");
		expect(first.attributes("style")).toContain("translateY(3000px)");
	});

	it("waits until the window is scrolled to the last 20 rows, then asks once", async () => {
		windowOf(SCREEN);
		const wrapper = mountList({ items: numbered(100), hasMore: true, overscan: 0, scroll: "window" });
		await flushPromises();
		expect(wrapper.emitted("more")).toBeUndefined();

		scrollWindowTo(71 * ROW);
		await flushPromises();
		expect(wrapper.emitted("more")).toHaveLength(1);
	});

	it("says which row is at the top of the screen when it changes", async () => {
		windowOf(SCREEN);
		const wrapper = mountList({ items: numbered(5000), overscan: 5, scroll: "window" });
		await flushPromises();
		expect(wrapper.emitted("top")).toBeUndefined();

		scrollWindowTo(3000 + 10);
		await flushPromises();

		// Row 100 spans 3000-3030, so at 3010 it is the first row on screen, whatever is drawn above it.
		expect(wrapper.emitted("top").at(-1)).toEqual([100]);
	});

	it("scrolls the window back to the top of the list", async () => {
		windowOf(SCREEN);
		vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(() => ({ top: 120 - window.scrollY }));
		window.scrollTo = vi.fn();
		const wrapper = mountList({ items: numbered(50), scroll: "window" });
		await flushPromises();

		wrapper.vm.scrollToTop();

		expect(window.scrollTo).toHaveBeenCalledWith(0, 120);
	});
});
