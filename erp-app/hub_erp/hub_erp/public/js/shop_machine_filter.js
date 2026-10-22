// License: MIT
// The shop's machine filter (shop/machine_filter.py): Brand > Machine Type > Machine on the left of Webshop's product
// list, and the search box over the list filters the list. It adds to Webshop's own list script and changes none of
// its files: the picked machines travel in the page address as `field_filters={"machine": [...]}`, the way Webshop's
// own filters do, so back, refresh and a link keep them. It does all this only when a company app names a tree
// (`hub_erp_shop_machine_filter`). Webshop's list waits for that answer before it draws; when the call answers
// `enabled: false`, nothing is changed and the page is Webshop's own, with its search drop-down and its paging.
(() => {
	if (!window.webshop || !webshop.ProductView) return;

	const API = "hub_erp.shop.machine_filter.";
	const LISTING = "webshop.webshop.api.get_product_filter_data";
	const params = () => frappe.utils.get_query_params();
	const escape = (text) => frappe.utils.escape_html(String(text ?? ""));
	const server = (method, args) => frappe.call({ method: API + method, args }).then((r) => r.message);

	let view = null; // Webshop's ProductView, once the page has made it
	const picked = new Map(); // machine code -> name

	// The tree's top level, asked once; Webshop's first draw of the list waits for it.
	let setup = null;
	const ask = () =>
		(setup ??= server("get_machine_nodes", {}).then(
			(answer) => {
				if (answer && answer.enabled) change_webshop();
				return answer;
			},
			() => null
		));

	const View = webshop.ProductView.prototype;
	const make = View.make;
	let ready = false;
	View.make = function (from_filters) {
		view = this;
		if (ready) return make.call(this, from_filters);
		ask().then(() => {
			ready = true;
			make.call(this, from_filters);
		});
	};

	// --- Webshop's list: the search term, the machine pick and the count ---------------------------------------------
	function change_webshop() {
		// The search box filters the list in place (with the machines picked), in place of Webshop's drop-down of ten.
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
					(node) => `<div class="mf-group" data-value="${escape(node.value)}">
						<button type="button" class="mf-toggle" aria-expanded="false">
							<span class="mf-chevron" aria-hidden="true"></span>
							<span class="mf-name">${escape(node.value || __("Other"))}</span>
							<span class="mf-count">${node.count}</span>
						</button>
						<div class="mf-children" hidden></div>
					</div>`
				)
				.join("");
		}
		return answer.nodes
			.map((node) => `<label class="mf-machine checkbox" title="${escape(node.value)}">
					<input type="checkbox" class="mf-box" value="${escape(node.value)}" data-name="${escape(node.label)}"
						${picked.has(node.value) ? "checked" : ""}>
					<span class="label-area">${escape(node.label)}<small class="text-muted"> ${escape(node.value)}</small>
					${answer.query ? `<small class="mf-path text-muted">${escape(node.group)}</small>` : ""}</span>
				</label>`)
			.join("");
	}

	function more_html(answer, start) {
		return answer.has_more ? `<button type="button" class="btn btn-sm btn-default mf-more" data-start="${start}">${__("Show more")}</button>` : "";
	}

	async function fill(container, path, query, start = 0) {
		const answer = await server("get_machine_nodes", { path: JSON.stringify(path), query: query || null, start });
		answer.query = query;
		container.find(".mf-more").remove();
		container.append(nodes_html(answer) + more_html(answer, start + 50));
		container.data("path", path).data("query", query || null);
		return answer;
	}

	function show_chips(box) {
		const holder = box.find(".mf-picked").empty();
		picked.forEach((name, code) => {
			holder.append(
				`<button type="button" class="mf-chip" data-code="${escape(code)}" title="${__("Remove")}">${escape(name)} <span aria-hidden="true">&times;</span></button>`
			);
		});
		holder.toggleClass("hidden", !picked.size);
	}

	function commit(box) {
		if (!view) return;
		view.field_filters = view.field_filters || {};
		if (picked.size) view.field_filters.machine = [...picked.keys()];
		else delete view.field_filters.machine;
		view.from_filters = true;
		show_chips(box);
		view.change_route_with_filters();
	}

	async function build() {
		if (!$("#product-filters").length) return;
		const answer = await ask();
		if (!answer || !answer.enabled) return;
		const box = $(`
			<div class="mb-4 filter-block pb-5 machine-filter">
				<div class="filter-label mb-3">${escape(answer.label)}</div>
				<input type="search" class="form-control form-control-sm mb-2 mf-find" placeholder="${__("Model number or name")}">
				<div class="mf-picked hidden"></div>
				<div class="mf-tree"></div>
				<div class="mf-found hidden"></div>
			</div>`);
		$("#product-filters .title-section").after(box);
		// Webshop hides its filters below 768 px and draws no button to open them (all-products/index.html).
		const opener = $(`<button type="button" class="btn btn-default d-md-none mb-4 mf-open" aria-controls="product-filters" aria-expanded="false">${escape(answer.label)}</button>`);
		$("#product-filters").before(opener);
		opener.on("click", () => {
			const open = $("#product-filters").toggleClass("show").hasClass("show");
			opener.attr("aria-expanded", open);
		});
		const tree = box.find(".mf-tree");
		const found = box.find(".mf-found");
		tree.append(nodes_html(answer));

		const codes = (() => {
			try {
				return JSON.parse(params().field_filters || "{}").machine || [];
			} catch (error) {
				return [];
			}
		})();
		if (codes.length) {
			const names = await server("get_machine_names", { codes: JSON.stringify(codes) });
			codes.forEach((code) => picked.set(code, (names.find((n) => n.value === code) || {}).label || code));
			show_chips(box);
		}

		box.on("click", ".mf-toggle", async function () {
			const group = $(this).closest(".mf-group");
			const children = group.children(".mf-children");
			const open = $(this).attr("aria-expanded") !== "true";
			$(this).attr("aria-expanded", open);
			children.prop("hidden", !open);
			if (open && !children.children().length) {
				const path = [...(group.parent().data("path") || []), group.data("value")];
				await fill(children, path);
			}
		});
		box.on("click", ".mf-more", async function () {
			const holder = $(this).parent();
			await fill(holder, holder.data("path"), holder.data("query"), cint($(this).data("start")));
		});
		box.on("change", ".mf-box", function () {
			const code = String($(this).val());
			if (this.checked) picked.set(code, $(this).data("name"));
			else picked.delete(code);
			box.find(`.mf-box[value="${CSS.escape(code)}"]`).prop("checked", this.checked);
			commit(box);
		});
		box.on("click", ".mf-chip", function () {
			const code = String($(this).data("code"));
			picked.delete(code);
			box.find(`.mf-box[value="${CSS.escape(code)}"]`).prop("checked", false);
			commit(box);
		});
		box.on(
			"input",
			".mf-find",
			frappe.utils.debounce(async function () {
				const query = $(this).val().trim();
				found.empty().toggleClass("hidden", query.length < 2);
				tree.toggleClass("hidden", query.length >= 2);
				if (query.length >= 2) await fill(found, [], query);
			}, 300)
		);
	}

	// --- On a part's page: the machines it fits, each a link to that machine's parts -----------------------------------
	async function show_fits() {
		// The code line is on every part's page (item_details.html); the cart and wish list marks only when they show.
		const code = $(".item-main .product-code > span").last().text().trim() || $(".item-main [data-item-code]").first().data("item-code");
		if (!code) return;
		const answer = await server("get_machines_for_part", { item_code: code });
		if (!answer || !answer.total) return;
		const links = answer.nodes
			.map((node) => {
				const query = encodeURIComponent(JSON.stringify({ machine: [node.value] }));
				return `<li><a href="/all-products?field_filters=${query}">${escape(node.label)}</a> <small class="text-muted">${escape(node.value)} &middot; ${escape(node.group)}</small></li>`;
			})
			.join("");
		$(".item-main .product-description").after(
			`<details class="mf-fits mt-4"><summary>${__("Fits {0} machines", [answer.total])}</summary><ul>${links}</ul>${
				answer.has_more ? `<small class="text-muted">${__("The first 50 of {0}", [answer.total])}</small>` : ""
			}</details>`
		);
	}

	$(build);
	$(show_fits);
})();
