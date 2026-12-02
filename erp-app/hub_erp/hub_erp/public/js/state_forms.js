// License: MIT
// Which Desk boxes get the State / Province drop-down: the boxes of the list `hub_erp_state_fields` (hooks.py, state_list/fields.py),
// which reaches the browser in the boot (`frappe.boot.hub_state_fields`, `{DocType: {state field: country}}`). Each one is handed to
// the one helper, `hub_erp.state_box.use` (state_box.js), which finds the box's country and follows it. See docs/erp-app/state-province.md.
//
// - A form: the form script of each listed DocType, registered here with the framework's `frappe.ui.form.on`, turns its boxes in `setup`,
//   before the form is first drawn. A listed table DocType's boxes are turned in the form of a row (`form_render`).
// - A Quick Entry dialog: the framework's QuickEntryForm turns a listed DocType's boxes after it draws its dialog. The ERP's Quick Entry of
//   a Customer, a Supplier and a Contact asks for an address with `state` and `country_address` (`country` is the Customer's own), so
//   that pair is turned too.
//
// This leans on the framework version 16 calling a form's `setup` handlers after it makes the form's fields, on a row's `form_render` with the open
// row in `frm.cur_grid`, and on `QuickEntryForm.prototype.render_dialog` drawing the dialog (public/js/frappe/form/quick_entry.js).
// When the framework is upgraded, open a Customer's Quick Entry, pick a country and check the State box lists its states by name.
(() => {
	const listed = frappe.boot?.hub_state_fields || {};
	const QUICK_ENTRY_ADDRESS = { state: "country_address" };

	function useAll(layout, rows) {
		for (const [fieldname, country] of Object.entries(rows || {})) hub_erp.state_box.use(layout, fieldname, country);
	}

	for (const [doctype, rows] of Object.entries(listed)) {
		frappe.ui.form.on(doctype, {
			setup(frm) {
				if (frm.doctype === doctype) useAll(frm.layout, rows);
			},
			form_render(frm, cdt, cdn) {
				const row = frm.cur_grid;
				if (cdt === doctype && row?.doc?.name === cdn) useAll(row.grid_form?.layout, rows);
			},
		});
	}

	const QuickEntryForm = frappe.ui.form.QuickEntryForm;
	if (!QuickEntryForm) return;

	const render_dialog = QuickEntryForm.prototype.render_dialog;
	QuickEntryForm.prototype.render_dialog = function (...args) {
		const answer = render_dialog.apply(this, args);
		const address = this.fields_dict?.country_address ? QUICK_ENTRY_ADDRESS : {};
		useAll(this, { ...listed[this.doctype], ...address });

		return answer;
	};
})();
