// License: MIT
// The shop's finished good filter (shop/finished_good_filter.py): a tree of finished goods on the left of Webshop's product list (its
// levels are the company's, for example Brand > Type > Model), and the search box over the list filters the list. It
// adds to Webshop's own list script and changes none of its files: the picked finished goods travel in the page address as
// `field_filters={"finished_good": [...]}`, the way Webshop's own filters do, so back, refresh and a link keep them. It does
// all this only when a tree is set (Shop Finished Good Filter Settings).
// Webshop's list waits for that answer before it draws; when the call answers
// `enabled: false`, nothing is changed and the page is Webshop's own, with its search drop-down and its paging.
// With finished goods picked, the drawing cards of those that have a drawing in the shop sit above the list
// (shop_drawing_cards.js), and on a part's page each finished good it fits links to the part on that finished good's drawing.
(() => {
	if (!window.webshop || !webshop.ProductView) return;

	const API = "hub_erp.shop.finished_good_filter.";
	const DRAWINGS = "hub_erp.exploded_view.shop.";
	const LISTING = "webshop.webshop.api.get_product_filter_data";
	const params = () => frappe.utils.get_query_params();
	const escape = (text) => frappe.utils.escape_html(String(text ?? ""));
	const server = (method, args, prefix = API) => frappe.call({ method: prefix + method, args }).then((r) => r.message);
	const picked_in_address = () => {
		try {
			const finished_goods = JSON.parse(params().field_filters || "{}").finished_good || [];
			return Array.isArray(finished_goods) ? finished_goods.map(String) : [];
		} catch (error) {
			return [];
		}
	};

	let view = null; // Webshop's ProductView, once the page has made it
	const picked = new Map(); // finished good code -> name

	// The tree's top level, asked once; Webshop's first draw of the list waits for it.
	let setup = null;
	let enabled = false;
	const ask = () =>
		(setup ??= server("get_finished_good_nodes", {}).then(
			(answer) => {
				enabled = Boolean(answer && answer.enabled);
				if (enabled) change_webshop();
				return answer;
			},
			() => null
		));

	const View = webshop.ProductView.prototype;
	const make = View.make;
	let ready = false;
	View.make = function (from_filters) {
		view = this;
		if (ready) {
			make.call(this, from_filters);
			return place_drawings(this);
		}
		ask().then((answer) => {
			ready = true;
			make.call(this, from_filters);
			place_drawings(this);
		});
	};

	// --- The drawing cards above the list ----------------------------------------------------------------------------
	// Webshop empties the list's section on every draw, so the one holder is put back under the search bar each time, and
	// it asks again only when the pick has changed.
	let cards = null;
	function place_drawings(product_view) {
		const drawing_cards = window.hub_erp && hub_erp.shop && hub_erp.shop.drawing_cards;
		if (!drawing_cards || !enabled) return;
		cards ??= drawing_cards.create({
			fetch: (codes) => server("shop_drawings", { finished_goods: JSON.stringify(codes) }, DRAWINGS),
			storage: window.sessionStorage,
			reducedMotion: () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
			translate: __,
			escape,
		});
		const toolbar = product_view.products_section.find(".toolbar").first();
		if (toolbar.length) toolbar.after(cards.node);
		else product_view.products_section.prepend(cards.node);
		cards.show(picked_in_address());
	}

	// --- Webshop's list: the search term, the finished good pick and the count ---------------------------------------------
	function change_webshop() {
		// The search box filters the list in place (with the finished goods picked), in place of Webshop's drop-down of ten.
		webshop.ProductSearch = class {
			constructor() {
				const box = $("#search-box");
				box.val(view.search ?? params().search ?? "");
				if (view.refocus) {
					view.refocus = false;
					box.trigger("focus");
					const end = box.val().length;
					box[0].setSelectionRange(end, end);
				}
				const apply = () => {
					const term = box.val().trim();
					if (term === (view.search ?? params().search ?? "")) return;
					view.search = term;
					view.refocus = true;
					view.from_filters = true;
					view.change_route_with_filters();
				};
				box.on("input", frappe.utils.debounce(apply, 350));
				box.on("keydown", (event) => {
					if (event.key === "Enter") {
						event.preventDefault();
						apply();
					}
				});
			}
		};

		const get_query_filters = View.get_query_filters;
		View.get_query_filters = function () {
			const search = this.search ?? params().search ?? "";
			return { ...get_query_filters.call(this), search: search || null };
		};

		// Webshop's version, with `search` kept in the address.
		View.change_route_with_filters = function () {
			const route_params = params();
			let start = this.if_key_exists(route_params.start) || 0;
			if (this.from_filters) start = 0;
			const query_string = this.get_query_string({
				start: start,
				search: this.search ?? route_params.search,
				field_filters: JSON.stringify(this.if_key_exists(this.field_filters)),
				attribute_filters: JSON.stringify(this.if_key_exists(this.attribute_filters)),
			});
			window.history.pushState("filters", "", `${location.pathname}?` + query_string);
			$(".page_content input").prop("disabled", true);
			this.make(true);
			$(".page_content input").prop("disabled", false);
		};

		// The listing call also answers `total_count`; show "1-24 of 16,033 parts" where Webshop has an empty corner.
		const call = frappe.call;
		frappe.call = function (opts) {
			if (opts && opts.method === LISTING && opts.callback) {
				const original = opts.callback;
				opts.callback = (result) => {
					if (view && result && result.message) {
						view.total_count = result.message.total_count;
						view.products = result.message.items || [];
						view.product_count = result.message.items_count;
					}
					original(result);
				};
			}
			return call.call(this, opts);
		};
		const add_paging_section = View.add_paging_section;
		View.add_paging_section = function (settings) {
			add_paging_section.call(this, settings);
			if (this.total_count == null || !this.products) return;
			const start = cint(params().start || 0);
			const shown = this.products.length;
			const text = shown ? __("{0}-{1} of {2} parts", [start + 1, start + shown, format_number(this.total_count, null, 0)]) : "";
			$(".product-paging-area .col-3").text(text).addClass("text-muted");
		};
	}

	// --- The box on the left -----------------------------------------------------------------------------------------
	function nodes_html(answer) {
		if (answer.kind === "groups") {
			return answer.nodes
				.map(
					(node) => `<div class="fgf-group" data-value="${escape(node.value)}">
						<button type="button" class="fgf-toggle" aria-expanded="false">
							<span class="fgf-chevron" aria-hidden="true"></span>
							<span class="fgf-name">${escape(node.value || __("Other"))}</span>
							<span class="fgf-count">${node.count}</span>
						</button>
						<div class="fgf-children" hidden></div>
					</div>`
				)
				.join("");
		}
		return answer.nodes
			.map((node) => `<label class="fgf-finished-good checkbox" title="${escape(node.value)}">
					<input type="checkbox" class="fgf-box" value="${escape(node.value)}" data-name="${escape(node.label)}"
						${picked.has(node.value) ? "checked" : ""}>
					<span class="label-area"><span class="fgf-label">${escape(node.label)}</span>
					<small class="fgf-model text-muted">${escape(node.value)}</small>
					${answer.query ? `<small class="fgf-path text-muted">${escape(node.group)}</small>` : ""}</span>
				</label>`)
			.join("");
	}

	function more_html(answer, start) {
		return answer.has_more ? `<button type="button" class="btn btn-sm btn-default fgf-more" data-start="${start}">${__("Show more")}</button>` : "";
	}

	async function fill(container, path, query, start = 0) {
		const answer = await server("get_finished_good_nodes", { path: JSON.stringify(path), query: query || null, start });
		answer.query = query;
		container.find(".fgf-more").remove();
		container.append(nodes_html(answer) + more_html(answer, start + 50));
		container.data("path", path).data("query", query || null);
		return answer;
	}

	// The chips sit in a one-line slot that is always there, so picking a machine never moves the list under it. They scroll
	// sideways; a fade shows on each side that has chips out of sight.
	function show_fade(holder) {
		const room = holder.scrollWidth - holder.clientWidth;
		const before = holder.scrollLeft > 1;
		const after = holder.scrollLeft < room - 1;
		holder.dataset.fade = before && after ? "both" : before ? "start" : after ? "end" : "none";
	}

	function show_chips(box, newest) {
		const holder = box.find(".fgf-picked").empty();
		if (!picked.size) holder.append(`<span class="fgf-none text-muted">${__("No machine picked")}</span>`);
		picked.forEach((name, code) => {
			holder.append(
				`<button type="button" class="fgf-chip" data-code="${escape(code)}" title="${__("Remove")}">${escape(name)} <span aria-hidden="true">&times;</span></button>`
			);
		});
		const slot = holder[0];
		const chip = newest == null ? null : holder.find(".fgf-chip").filter((i, element) => element.dataset.code === newest)[0];
		slot.scrollLeft = chip ? chip.offsetLeft + chip.offsetWidth - slot.clientWidth : 0;
		show_fade(slot);
	}

	function commit(box, newest) {
		if (!view) return;
		view.field_filters = view.field_filters || {};
		if (picked.size) view.field_filters.finished_good = [...picked.keys()];
		else delete view.field_filters.finished_good;
		view.from_filters = true;
		show_chips(box, newest);
		view.change_route_with_filters();
	}

	async function build() {
		if (!$("#product-filters").length) return;
		const answer = await ask();
		if (!answer || !answer.enabled) return;
		const box = $(`
			<div class="mb-4 filter-block pb-5 finished-good-filter">
				<div class="filter-label mb-3">${escape(answer.label)}</div>
				<input type="search" class="form-control form-control-sm mb-2 fgf-find" placeholder="${__("Model number or name")}">
				<div class="fgf-picked"></div>
				<div class="fgf-tree"></div>
				<div class="fgf-found hidden"></div>
			</div>`);
		$("#product-filters .title-section").after(box);
		// Webshop hides its filters below 768 px and draws no button to open them (all-products/index.html).
		const opener = $(`<button type="button" class="btn btn-default d-md-none mb-4 fgf-open" aria-controls="product-filters" aria-expanded="false">${escape(answer.label)}</button>`);
		$("#product-filters").before(opener);
		opener.on("click", () => {
			const open = $("#product-filters").toggleClass("show").hasClass("show");
			opener.attr("aria-expanded", open);
		});
		const tree = box.find(".fgf-tree");
		const found = box.find(".fgf-found");
		show_chips(box);
		box.find(".fgf-picked").on("scroll", function () {
			show_fade(this);
		});
		tree.append(nodes_html(answer));

		const codes = picked_in_address();
		if (codes.length) {
			const names = await server("get_finished_good_names", { codes: JSON.stringify(codes) });
			codes.forEach((code) => picked.set(code, (names.find((n) => n.value === code) || {}).label || code));
			show_chips(box);
		}

		box.on("click", ".fgf-toggle", async function () {
			const group = $(this).closest(".fgf-group");
			const children = group.children(".fgf-children");
			const open = $(this).attr("aria-expanded") !== "true";
			$(this).attr("aria-expanded", open);
			children.prop("hidden", !open);
			if (open && !children.children().length) {
				const path = [...(group.parent().data("path") || []), group.data("value")];
				await fill(children, path);
			}
		});
		box.on("click", ".fgf-more", async function () {
			const holder = $(this).parent();
			await fill(holder, holder.data("path"), holder.data("query"), cint($(this).data("start")));
		});
		box.on("change", ".fgf-box", function () {
			const code = String($(this).val());
			if (this.checked) picked.set(code, $(this).data("name"));
			else picked.delete(code);
			box.find(`.fgf-box[value="${CSS.escape(code)}"]`).prop("checked", this.checked);
			commit(box, this.checked ? code : null);
		});
		box.on("click", ".fgf-chip", function () {
			const code = String($(this).data("code"));
			picked.delete(code);
			box.find(`.fgf-box[value="${CSS.escape(code)}"]`).prop("checked", false);
			commit(box);
		});
		box.on(
			"input",
			".fgf-find",
			frappe.utils.debounce(async function () {
				const query = $(this).val().trim();
				found.empty().toggleClass("hidden", query.length < 2);
				tree.toggleClass("hidden", query.length >= 2);
				if (query.length >= 2) await fill(found, [], query);
			}, 300)
		);
	}

	// --- On a part's page: the finished goods it fits, each a link to that finished good's parts -----------------------------------
	async function show_fits() {
		// The code line is on every part's page (item_details.html); the cart and wish list marks only when they show.
		const code = $(".item-main .product-code > span").last().text().trim() || $(".item-main [data-item-code]").first().data("item-code");
		if (!code) return;
		const answer = await server("get_finished_goods_for_part", { item_code: code });
		if (!answer || !answer.total) return;
		const links = answer.nodes
			.map((node) => {
				const query = encodeURIComponent(JSON.stringify({ finished_good: [node.value] }));
				return `<li data-finished-good="${escape(node.value)}"><a href="/all-products?field_filters=${query}">${escape(node.label)}</a> <small class="text-muted">${escape(node.value)} &middot; ${escape(node.group)}</small></li>`;
			})
			.join("");
		$(".item-main .product-description").after(
			`<details class="fgf-fits mt-4"><summary>${answer.total === 1 ? __("Fits 1 finished good") : __("Fits {0} finished goods", [answer.total])}</summary><ul>${links}</ul>${
				answer.has_more ? `<small class="text-muted">${__("The first 50 of {0}", [answer.total])}</small>` : ""
			}</details>`
		);
		// The finished goods whose drawing in the shop shows the part get a link to it, flown to the part's callout.
		const drawings = await server("shop_drawings_for_part", { item_code: code }, DRAWINGS).catch(() => null);
		$(".fgf-fits li[data-finished-good]").each(function () {
			const found = drawings && drawings[$(this).attr("data-finished-good")];
			if (!found) return;
			$(this).append(
				` <a class="fgf-drawing" href="${escape(found.url)}">${escape(__("See it on the drawing ({0})", [found.callouts[0]]))}</a>`
			);
		});
	}

	$(build);
	$(show_fits);
})();
