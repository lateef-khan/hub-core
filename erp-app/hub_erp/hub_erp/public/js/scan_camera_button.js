// License: MIT
// The phone's way to scan a pick sheet (`scan_to_open.js`): a camera button in the page header, next to the framework's own
// search button. It opens the framework's camera scanner (`frappe.ui.Scanner`) and opens the sheet whose number it reads.
//
// The framework version 16 has no hook for the header: each page draws its own `.standard-items-section`, with the search button first
// (`#small-search-button`, shown only on a phone, by the awesome bar's `setup_correct_button`). So the button is added to
// a page when Desk shows it, and shown on a phone only, as the framework does for its search button. The icon is the framework's own
// Lucide `icon-camera`. When the framework is upgraded, open a list and a form on a phone and check the button still sits next
// to the search button and has the same background and size.
(() => {
	const BUTTON_CLASS = "hub-scan-camera";

	function open_camera() {
		new frappe.ui.Scanner({
			dialog: true,
			multiple: false,
			on_scan(data) {
				const text = data?.result?.text;
				if (text) hub_erp.scan_to_open.open(text);
			},
		});
	}

	function add_button(wrapper) {
		const $section = $(wrapper).find(".standard-items-section").first();
		if (!$section.length) return;

		let $button = $section.find(`.${BUTTON_CLASS}`);
		if (!$button.length) {
			// The same markup as the framework's search button (`page.html`): `search-bar` gives the icon colour and spacing,
			// and the `search-icon` span gives the rounded background and padding. Without the span the camera had
			// no background, so it did not line up with the buttons next to it. The framework puts a 10px right margin on
			// `search-bar` only on a form (`mobile.scss`), so on a list the two boxes touched; the inline margin gives
			// the same gap on every page.
			$button = $(
				`<button class="btn-reset search-bar ${BUTTON_CLASS}" style="margin-right: 10px" aria-label="${__("Scan a pick sheet")}">
					<span class="search-icon">${frappe.utils.icon("camera", "sm")}</span>
				</button>`
			).on("click", open_camera);

			const $search = $section.find("#small-search-button");
			if ($search.length) $button.insertBefore($search);
			else $button.prependTo($section);
		}

		$button.toggleClass("hidden", !frappe.is_mobile());
	}

	$(document).on("page-change", (_event, page) => add_button(page));
	$(document).on("form-refresh", (_event, frm) => add_button(frm.wrapper));
})();
