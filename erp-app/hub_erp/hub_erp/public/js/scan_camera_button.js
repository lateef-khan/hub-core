// License: MIT
// The phone's way to scan a pick sheet (`scan_to_open.js`): a camera button in the page header, next to Frappe's own
// search button. It opens Frappe's camera scanner (`frappe.ui.Scanner`) and opens the sheet whose number it reads.
//
// Frappe 16 has no hook for the header: each page draws its own `.standard-items-section`, with the search button first
// (`#small-search-button`, shown only on a phone, by the awesome bar's `setup_correct_button`). So the button is added to
// a page when Desk shows it, and shown on a phone only, as Frappe does for its search button. The icon is Frappe's own
// Lucide `icon-camera`. When Frappe is upgraded, open a list and a form on a phone and check the button still sits next
// to the search button.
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
			// `search-bar` gives it the search button's icon colour and spacing.
			$button = $(
				`<button class="btn-reset search-bar ${BUTTON_CLASS}" aria-label="${__("Scan a pick sheet")}">${frappe.utils.icon("camera", "sm")}</button>`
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
