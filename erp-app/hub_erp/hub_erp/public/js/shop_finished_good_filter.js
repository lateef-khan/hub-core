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
// The list itself is one scrolling list of the parts (shop_grid.bundle.js): it draws the cards with Webshop's own card methods and
// loads the next page as the visitor scrolls, in place of Webshop's Prev and Next buttons.
(() => {
	if (!window.webshop || !webshop.ProductView) return;

	const API = "hub_erp.shop.finished_good_filter.";
	const DRAWINGS = "hub_erp.exploded_view.shop.";
	const LISTING = "webshop.webshop.api.get_product_filter_data";
	const CART = "webshop.webshop.shopping_cart.cart.update_cart";
	const WISHLIST = "webshop.webshop.doctype.wishlist.wishlist.";
	const params = () => frappe.utils.get_query_params();
	const escape = (text) => frappe.utils.escape_html(String(text ?? ""));
	// Every call of this file reads the shop's parts: `hub_erp.data` (hub_data.bundle.js) loads before it.
	const server = (method, args, prefix = API) => hub_erp.data.read("Item", prefix + method, args);
	const picked_in_address = () => {
		try {
			const finished_goods = JSON.parse(params().field_filters || "{}").finished_good || [];
			return Array.isArray(finished_goods) ? finished_goods.map(String) : [];
		} catch {
			return [];
		}
	};

	// The names of the finished goods the address names (the chips, and the no-results line), asked once.
	let address_names = null;
	const names_in_address = () =>
		(address_names ??= picked_in_address().length
			? server("get_finished_good_names", { codes: JSON.stringify(picked_in_address()) })
			: Promise.resolve([]));

	let view = null; // Webshop's ProductView, once the page has made it
	let grid = null; // the scrolling list of parts, while the page shows one
	let first_draw = true; // the page has not drawn its list yet: a visit back to its address may put the list back
	const picked = new Map(); // finished good code -> name
	// A finished good's name in `names_in_address()`'s answer, or its code when the answer has none.
	const label_of = (names, code) => names.find((one) => one.value === code)?.label || code;

	// The tree's top level, asked once; Webshop's first draw of the list waits for it.
	let setup = null;
	let enabled = false;
	const ask = () =>
		(setup ??= server("get_finished_good_nodes", {}).then(
			(answer) => {
				enabled = Boolean(answer?.enabled);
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
		// The list draws only the parts on screen, so the browser cannot put the page back where it was: the list does.
		if (first_draw) history.scrollRestoration = "manual";
		if (grid) grid.destroy();
		grid = null;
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
		const drawing_cards = window.hub_erp?.shop?.drawing_cards;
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

		// The listing call also answers `total_count`; the scrolling list shows it as "16,033 parts" over the list.
		// data-call-ok: this wraps the calls Webshop's own scripts make; Hub Core's own calls go through hub_erp.data.
		const call = frappe.call;
		frappe.call = function (opts) { // data-call-ok: the same wrapper
			// A part added to the cart or the wish list stays so in the list when its row is drawn again.
			if (opts?.callback && (opts.method === CART || String(opts.method).startsWith(WISHLIST))) {
				const original = opts.callback;
				opts.callback = (result) => {
					if (grid && !result?.exc) {
						const code = opts.args?.item_code;
						if (opts.method === CART) grid.patchItem(code, { in_cart: cint(opts.args.qty) > 0 ? 1 : 0 });
						else grid.patchItem(code, { wished: opts.method.endsWith("add_to_wishlist") ? 1 : 0 });
					}
					original(result);
				};
			}
			if (opts?.method === LISTING && opts.callback) {
				const original = opts.callback;
				opts.callback = (result) => {
					if (view && result?.message) {
						view.total_count = result.message.total_count;
						view.products = result.message.items || [];
						view.product_count = result.message.items_count;
					}
					original(result);
				};
			}
			return call.call(this, opts);
		};
		// The parts load as the visitor scrolls, so Webshop's Prev and Next buttons give way to the list's own links (ShopGrid.vue).
		const add_paging_section = View.add_paging_section;
		View.add_paging_section = function (settings) {
			if (!scrolling_list()) return add_paging_section.call(this, settings);
			$(".product-paging-area").remove();
		};

		const render_grid_view = View.render_grid_view;
		View.render_grid_view = function (items, settings) {
			if (!scrolling_list()) return render_grid_view.call(this, items, settings);
			this.prepare_product_area_wrapper("grid");
			grid = mount_grid(this, items, settings);
			first_draw = false;
		};
		// Grid and list are one scrolling list, so the list view is drawn by it too.
		const render_list_view = View.render_list_view;
		View.render_list_view = function (items, settings) {
			if (!scrolling_list()) return render_list_view.call(this, items, settings);
		};
		const bind_view_toggler_actions = View.bind_view_toggler_actions;
		View.bind_view_toggler_actions = function () {
			bind_view_toggler_actions.call(this);
			if (!scrolling_list()) return;
			// Webshop's buttons hide one area and show the other; the one list stays in the grid's area.
			$("#list").on("click", () => switch_view("list"));
			$("#image-view").on("click", () => switch_view("grid"));
		};

		// A search or a pick that fits no part says so and offers the way out.
		const render_no_products_section = View.render_no_products_section;
		View.render_no_products_section = function (error) {
			const term = this.search ?? params().search ?? "";
			const codes = picked_in_address();
			if (error || !(codes.length || term)) return render_no_products_section.call(this, error);
			const section = this.products_section;
			names_in_address().then((found) => {
				if (section.find(".shop-no-parts").length) return;
				section.append(no_parts_html(codes.map((code) => picked.get(code) || label_of(found, code)), term));
				section.find(".shop-no-parts-machine").on("click", () => clear_search_and_picks(false));
				section.find(".shop-no-parts-all").on("click", () => clear_search_and_picks(true));
			});
		};
	}

	// --- The scrolling list --------------------------------------------------------------------------------------------------
	const scrolling_list = () => window.hub_erp?.shop?.grid;

	function switch_view(name) {
		$("#products-grid-area").removeClass("hidden");
		if (grid) grid.setView(name);
	}

	// Webshop's own card and list row markup, one part at a time, as its ProductGrid and ProductList make them.
	function item_markup(settings) {
		const cards = Object.create(webshop.ProductGrid.prototype);
		const rows = Object.create(webshop.ProductList.prototype);
		const title = (item, longest) => {
			const text = item.web_item_name || item.item_name || item.item_code || "";
			return text.length > longest ? text.substr(0, longest) + "..." : text;
		};
		return (item, view_name) => {
			if (view_name === "list") {
				const name = title(item, 200);
				return `<div class="row list-row w-100 mb-4">${rows.get_image_html(item, name, settings)}${rows.get_row_body_html(item, name, settings)}</div>`;
			}
			const name = title(item, 90);
			return `<div class="col-sm-4 item-card"><div class="card text-left">${cards.get_image_html(item, name)}${cards.get_card_body_html(item, name, settings)}</div></div>`;
		};
	}

	function address_with(start) {
		const query = { ...params() };
		if (start) query.start = start;
		else delete query.start;
		const text = frappe.utils.get_url_from_dict(query);
		return text ? `${location.pathname}?${text}` : location.pathname;
	}

	function mount_grid(product_view, items, settings) {
		const navigation = performance.getEntriesByType("navigation")[0];
		const page_length = settings.products_per_page || items.length || 24;
		return hub_erp.shop.grid.mount(product_view.products_section.find("#products-grid-area")[0], {
			first: { items, start: cint(params().start || 0), pageLength: page_length, total: product_view.total_count ?? null },
			fetchPage: (start) =>
				server(LISTING, { query_args: { ...product_view.get_query_filters(), start, from_filters: false } }, "")
					.then((message) => {
						if (!message || message.exc) throw new Error("The listing call failed");
						return { items: message.items || [], total: message.total_count ?? null };
					}),
			render: item_markup(settings),
			view: product_view.preference === "List View" ? "list" : "grid",
			labels: {
				count: (total) => (total === 1 ? __("1 part") : __("{0} parts", [format_number(total, null, 0)])),
				failed: __("Could not load more parts"),
				retry: __("Try again"),
				previous: __("Previous parts"),
				next: __("More parts"),
				pages: __("Pages"),
			},
			hrefFor: address_with,
			// The address follows the page under the top of the list; it adds no step to the visitor's history.
			onStart: (start) => history.replaceState(history.state, "", address_with(start)),
			storageKey: () => `hub_erp_shop_grid:${location.pathname}${location.search}`,
			storage: window.sessionStorage,
			restore: first_draw && !product_view.from_filters && ["back_forward", "reload"].includes(navigation?.type),
		});
	}

	function fit_heading(names, quoted, term) {
		return term ? __("No parts fit {0} and match {1}", [names, quoted]) : __("No parts fit {0}", [names]);
	}

	function no_parts_html(machines, term) {
		const names = machines.map(escape).join(", ");
		const quoted = escape(`\u201c${term}\u201d`);
		const heading = machines.length ? fit_heading(names, quoted, term) : __("No parts match {0}", [quoted]);
		const remove = machines.length === 1 ? __("Remove this machine") : __("Remove these machines");
		return `<div class="shop-no-parts frappe-card mt-4" role="status"><h3>${heading}</h3>
			${machines.length ? `<button type="button" class="btn btn-primary btn-sm shop-no-parts-machine">${remove}</button>` : ""}
			<button type="button" class="btn btn-default btn-sm shop-no-parts-all">${__("Search all parts")}</button></div>`;
	}

	// "Remove this machine" keeps the typed search; "Search all parts" drops the machines and the search.
	function clear_search_and_picks(with_search) {
		if (with_search) view.search = "";
		view.refocus = with_search;
		picked.clear();
		const box = $(".finished-good-filter");
		box.find(".fgf-box").prop("checked", false);
		commit(box);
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

	function nodes_of(path, query, start = 0) {
		return server("get_finished_good_nodes", { path: JSON.stringify(path), query: query || null, start });
	}

	function draw(container, path, query, answer, start = 0) {
		answer.query = query;
		container.find(".fgf-more").remove();
		container.append(nodes_html(answer) + more_html(answer, start + 50));
		container.data("path", path).data("query", query || null);
		return answer;
	}

	async function fill(container, path, query, start = 0) {
		return draw(container, path, query, await nodes_of(path, query, start), start);
	}

	// The chips sit in a one-line slot that is always there, so picking a machine never moves the list under it. They scroll
	// sideways; a fade shows on each side that has chips out of sight.
	function show_fade(holder) {
		const room = holder.scrollWidth - holder.clientWidth;
		const before = holder.scrollLeft > 1;
		const after = holder.scrollLeft < room - 1;
		holder.dataset.fade = fade_of(before, after);
	}

	function fade_of(before, after) {
		if (before && after) return "both";
		if (before) return "start";
		return after ? "end" : "none";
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
		const chip = newest == null ? null : holder.find(".fgf-chip").get().find((element) => element.dataset.code === newest);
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
		if (!answer?.enabled) return;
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
			const names = await names_in_address();
			codes.forEach((code) => picked.set(code, label_of(names, code)));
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
		// The search shows only the answer to the newest text, so two answers are never both added.
		hub_erp.search.box({
			input: box.find(".fgf-find"),
			ask: (query) => nodes_of([], query),
			show: (answer, query) => {
				found.empty().toggleClass("hidden", !answer);
				tree.toggleClass("hidden", !!answer);
				if (answer) draw(found, [], query, answer);
			},
			min_chars: 2,
		});
	}

	// --- On a part's page: the finished goods it fits, each a link to that finished good's parts -----------------------------------
	async function show_fits() {
		// The code line is on every part's page (item_details.html); the cart and wish list marks only when they show.
		const code = $(".item-main .product-code > span").last().text().trim() || $(".item-main [data-item-code]").first().data("item-code");
		if (!code) return;
		const answer = await server("get_finished_goods_for_part", { item_code: code });
		if (!answer?.total) return;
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
			const found = drawings?.[$(this).attr("data-finished-good")];
			if (!found) return;
			$(this).append(
				` <a class="fgf-drawing" href="${escape(found.url)}">${escape(__("See it on the drawing ({0})", [found.callouts[0]]))}</a>`
			);
		});
	}

	$(build);
	$(show_fits);
})();
