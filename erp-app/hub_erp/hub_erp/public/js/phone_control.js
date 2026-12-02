// License: MIT
// One phone box for every phone field in a Desk form. A Data field with the option "Phone" (Contact's phone rows, Address, Lead,
// Employee and the rest) is shown as the framework's own Phone control, the flag, the country picker (set to the country of System
// Settings) and the number box, which the framework shows for the field type Phone. The field type stays Data, so no stored value and no
// import changes. Loaded by `app_include_js` (hooks.py). It patches the framework at run time and changes no framework file.
//
// The control stores what a person typed after the country's code ("+1-5125550142"); the server writes every phone to one form
// on save (phone/hook.py), so what a person types and what is stored cannot differ for long.
//
// This leans on `frappe.ui.form.make_control` choosing the control by the field type (the framework version 16,
// public/js/frappe/form/controls/control.js), and on a form and the rows of its tables passing `frm` to it. A box outside a
// form (the list's filter row, a dialog) is left alone: a filter is text to match, not a number. When the framework is upgraded, open a
// Contact and check its phone rows still show the flag and the country picker.
(() => {
	const make_control = frappe.ui.form.make_control;

	frappe.ui.form.make_control = (opts) => {
		const { df, frm } = opts;
		const is_phone_box = frm && df.fieldtype === "Data" && df.options === "Phone";

		if (!is_phone_box || !frappe.ui.form.ControlPhone) return make_control(opts);

		const control = new frappe.ui.form.ControlPhone(opts);

		// The framework's style that puts the flag inside the box is keyed on the wrapper's type "Phone", not the field's "Data".
		control.$wrapper.attr("data-fieldtype", "Phone");

		return control;
	};
})();
