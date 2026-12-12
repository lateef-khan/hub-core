// License: MIT
(() => {
	const ListView = frappe.views?.ListView;
	if (!ListView) return;

	const FIND = "hub_erp.search.list_search.find";
	const WHY_PART = "/assets/hub_erp/frontend/list_search_why/";
	const WHY = "hub-list-search-why";
	const facts = () => frappe.boot?.hub_erp_search || {};

	const setup_filter_area = ListView.prototype.setup_filter_area;
	ListView.prototype.setup_filter_area = function () {
		if (!(facts().lists || []).includes(this.doctype)) return setup_filter_area.call(this);

		const filters = this.filters || [];
		this.filters = [];
		setup_filter_area.call(this);
		this.filters = filters;
		if (!this.filter_area) return;

		add_search_box(this);
		if (filters.length) {
			return this.filter_area.set(filters).catch(() => this.filter_area.clear(false));
		}
	};

	function add_search_box(listview) {
		const area = listview.filter_area;
		const doctype = listview.doctype;
		const $box = $('<div class="hub-list-search-box"><input type="search" class="form-control input-xs" autocomplete="off"></div>');
		const $input = $box.find("input").attr("aria-label", __("Search"));
		const $note = $('<div class="hub-list-search-note">').hide().prependTo(listview.$frappe_list);
		const why_lines = lines_of(listview);
		let found = null;

		listview.page.page_form.addClass("hub-list-search");
		area.set_standard_filter = (filters) => ({ non_standard_filters: filters, promise: Promise.resolve() });
		area.get_standard_filters = () => [];
		area.place_id_filter = () => {
			const phone = window.matchMedia("(max-width: 767.98px)").matches && area.$mobile_id_filter;
			const target = phone ? area.$mobile_id_filter : area.standard_filters_wrapper;
			if (target && $box.parent()[0] !== target[0]) target.prepend($box);
		};
		area.place_id_filter();

		const searching = hub_erp.search.box({
			input: $input,
			ask: (text) => hub_erp.data.read(doctype, FIND, { doctype, text }),
			show: (answer) => {
				found = answer || null;
				$note.text(__("Too many matches. Add a word or a number.")).toggle(Boolean(found?.too_many));
				area.refresh_list_view();
			},
			min_chars: facts().list_min_chars ?? 3,
		});

		const filters_of = listview.get_filters_for_args.bind(listview);
		listview.get_filters_for_args = () => {
			const filters = filters_of();
			return found ? [...filters, [doctype, "name", "in", found.names.length ? found.names : [""]]] : filters;
		};

		const search_params_of = listview.get_search_params.bind(listview);
		listview.get_search_params = () => {
			const shown = found;
			found = null;
			try {
				return search_params_of();
			} finally {
				found = shown;
			}
		};

		const count_str_of = listview.get_count_str.bind(listview);
		listview.get_count_str = () => {
			if (!found) return count_str_of();
			const bound = listview.count_upper_bound;
			listview.count_upper_bound = 0;
			try {
				return count_str_of();
			} finally {
				listview.count_upper_bound = bound;
			}
		};

		const render_list = listview.render_list.bind(listview);
		listview.render_list = (...args) => {
			const drawn = render_list(...args);
			why_lines.draw(found?.why || {});
			return drawn;
		};

		const no_result_of = listview.get_no_result_message.bind(listview);
		listview.get_no_result_message = () => {
			if (!found || found.names.length) return no_result_of();
			return frappe.ui.empty_state.html({
				icon: "search",
				title: __("Nothing found for {0}", [frappe.utils.escape_html($input.val().trim())]),
				description: __("A word is found from its start. A new record's words can take up to 15 minutes."),
			});
		};

		const clear = area.clear.bind(area);
		area.clear = (...args) => {
			searching.cancel();
			found = null;
			$input.val("");
			$note.hide();
			return clear(...args);
		};

		listview.hub_list_search = {
			set_text: (text) => {
				$input.val(text);
				searching.run();
			},
		};
	}

	function lines_of(listview) {
		const $host = $('<div class="hub-list-search-why-app">').hide().appendTo(listview.$frappe_list);
		let app = null;
		let draws = 0;
		const drop = () => {
			app?.destroy();
			app = null;
		};

		return {
			draw(why) {
				const draw = ++draws;
				drop();
				const rows = [];
				listview.$result.find(".list-row-container").each((_index, container) => {
					const name = $(container).find(".list-row-checkbox").attr("data-name");
					if (!why[name]) return;
					const target = $(`<div class="${WHY} hub-ui">`).appendTo(container)[0];
					rows.push({ target, reasons: why[name] });
				});
				if (!rows.length) return Promise.resolve();

				return frappe.require([`${WHY_PART}list_search_why.css`, `${WHY_PART}list_search_why.js`]).then(() => {
					if (draw !== draws) return;
					app = hub_erp.list_search_why.mount($host[0], rows, { formLink: frappe.utils.get_form_link });
				});
			},
		};
	}
})();
