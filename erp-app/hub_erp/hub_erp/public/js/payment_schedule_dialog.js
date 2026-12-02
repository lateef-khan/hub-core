// License: MIT
// Loaded by `app_include_js` (hooks.py).
//
// HACK(payreq-pencil): the ERP's "Select Payment Schedule" dialog (Create > Payment Request on a Sales Order,
// when Accounts Settings "Fetch Payment Schedule In Payment Request" is on) builds its Payment Schedules table
// with `in_place_edit: false` (make_payment_request_with_schedule, erpnext/public/js/controllers/transaction.js).
// The framework then draws a pencil on each row (grid_row.js). The pencil opens the framework's row editor "Editing Row #1"
// behind the dialog and hides the row, which looks like two broken dialogs. Setting `in_place_edit` to true
// removes the pencil. Remove this file, and its line in hooks.py, when the ERP fixes
// make_payment_request_with_schedule. Search for `HACK(payreq-pencil)` to find every piece.
(() => {
	const OriginalDialog = frappe.ui.Dialog;
	frappe.ui.Dialog = class extends OriginalDialog {
		constructor(opts = {}) {
			if (Array.isArray(opts.fields)) {
				const fields = opts.fields.map((df) =>
					df.fieldtype === "Table" && df.fieldname === "payment_schedules" ? { ...df, in_place_edit: true } : df
				);
				opts = { ...opts, fields };
			}
			super(opts);
		}
	};
})();
