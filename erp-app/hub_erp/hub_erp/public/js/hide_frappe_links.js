// License: MIT
// Hides the framework's own links from the Desk, for every user: its documentation, its About dialog and its
// support page. Loaded by `app_include_js` (hooks.py). It patches the framework at run time and changes no
// framework file. The Help menu rows that come from Navbar Settings are hidden by site setup instead
// (help_menu/help_menu.py).
//
// Each patch leans on how the framework version 16 builds a screen. When the framework is upgraded, open the Apps screen's
// avatar menu, a form's and a report's menu, a field's and a table's help, an empty list and the
// sidebar's Help row, and check they still show no framework link.
(() => {
	// The avatar menu on the Apps screen (/desk). The framework writes its About and Frappe Support rows into
	// the menu in desktop.js (`DesktopPage.setup_avatar`) and offers no hook to remove them, so drop
	// them from the options of the one Dropdown whose trigger is that avatar.
	const FRAPPE_AVATAR_ROWS = ["About", "Frappe Support"];
	const OriginalDropdown = frappe.ui.Dropdown;
	frappe.ui.Dropdown = class extends OriginalDropdown {
		constructor(opts = {}) {
			if ($(opts.trigger).is(".desktop-avatar") && Array.isArray(opts.options)) {
				const hidden = new Set(FRAPPE_AVATAR_ROWS.flatMap((label) => [label, __(label)]));
				opts = { ...opts, options: opts.options.filter((row) => !hidden.has(row.label)) };
			}
			super(opts);
		}
	};

	// The docs links of the sidebar's Help row: one list per page, all pointing at docs.erpnext.com.
	// A proxy that ignores writes keeps the list empty when an app adds its own page links later.
	frappe.help.help_links = new Proxy({}, { set: () => true });

	// Every other docs link is drawn from a DocType's `documentation` or a field's or Report's
	// `documentation_url`. Those values are left as they are, so saving a DocType or a Report keeps
	// them; only the drawing is stopped. The Documentation row of a form's, a list's, a board's and a
	// report's menu is added through `Page.add_dropdown_item`, so skip it there.
	const is_docs_label = (label) => label === "Documentation" || label === __("Documentation");
	const original_add_dropdown_item = frappe.ui.Page.prototype.add_dropdown_item;
	frappe.ui.Page.prototype.add_dropdown_item = function (opts) {
		if (is_docs_label(opts?.label)) return $();
		return original_add_dropdown_item.apply(this, arguments);
	};

	// An empty list shows the same docs link as a Documentation button.
	const original_empty_state = frappe.ui.empty_state;
	frappe.ui.empty_state = Object.assign(function (opts = {}) {
		const actions = (opts.actions || []).filter(
			(action) => !(action?.href && is_docs_label(action.label))
		);
		return original_empty_state.call(this, { ...opts, actions });
	}, original_empty_state);

	// A field's help icon and its "View Documentation" card. The card that shows a field's
	// description on click is still drawn, from a copy of the field without its docs link.
	const ControlInput = frappe.ui.form.ControlInput.prototype;
	ControlInput.set_doc_url = () => {};
	const original_show_description_on_click = ControlInput.show_description_on_click;
	ControlInput.show_description_on_click = function () {
		const df = this.df;
		this.df = { ...df, documentation_url: null };
		try {
			return original_show_description_on_click.apply(this, arguments);
		} finally {
			this.df = df;
		}
	};

	// A table's help icon, which its grid draws when it is first refreshed.
	const ControlTable = frappe.ui.form.ControlTable.prototype;
	const original_table_make = ControlTable.make;
	ControlTable.make = function () {
		const result = original_table_make.apply(this, arguments);
		if (this.grid) this.grid.set_doc_url = () => {};
		return result;
	};

	// Some docs links are written into a field's own text, such as the "Learn more" after Item's UOM
	// table, or the "See Item" in a description. Take every link to a host of the framework or the ERP out of
	// the page as it is drawn: a "Learn more" link goes, and any other link stays as plain text. Text
	// a person is editing is left alone, so saving a form never saves the change.
	const FRAPPE_HOST = /(^|\.)(frappe\.io|erpnext\.com)$/i;
	const is_frappe_link = (anchor) => {
		try {
			const url = new URL(anchor.href, location.href);
			return (
				FRAPPE_HOST.test(url.hostname) ||
				(url.hostname === "github.com" && url.pathname.toLowerCase().startsWith("/frappe/"))
			);
		} catch {
			return false;
		}
	};
	const scrub_links = (root) => {
		if (root.nodeType !== Node.ELEMENT_NODE) return;
		const anchors = [...root.querySelectorAll("a[href]")];
		if (root.matches("a[href]")) anchors.push(root);
		for (const anchor of anchors) {
			if (!is_frappe_link(anchor) || anchor.closest("[contenteditable], .ql-editor")) continue;
			if (/^learn more/i.test(anchor.textContent.trim())) anchor.remove();
			else anchor.replaceWith(document.createTextNode(anchor.textContent));
		}
	};
	new MutationObserver((mutations) =>
		mutations.forEach((mutation) => mutation.addedNodes.forEach(scrub_links))
	).observe(document.documentElement, { childList: true, subtree: true });
	$(() => scrub_links(document.body));
})();
