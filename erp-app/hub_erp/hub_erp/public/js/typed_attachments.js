// License: MIT
// Typed attachments: the form sidebar's "Attach File" first asks what kind of file it is and what language
// it is in, then opens Frappe's own uploader. Each file the uploader saves gets those two values on its File
// record (`document_type` and `file_language`, made by typed_attachments/apply.py). Loaded by `app_include_js`
// (hooks.py). It patches Frappe at run time and changes no Frappe file.
//
// Frappe's upload call saves only the fields it knows, so the values are written to the File right after it
// is saved. Both are optional: Continue with nothing picked attaches a plain file. A file attached to an
// Attach field, or dropped onto the form, skips the dialog; set its type on the File record.
//
// This leans on `frappe.ui.form.Attachments.new_attachment` and `attachment_uploaded` (Frappe 16,
// public/js/frappe/form/sidebar/attachments.js). When Frappe is upgraded, attach a file from a form's
// sidebar and check the dialog shows and the File gets its type.
(() => {
	const Attachments = frappe.ui.form.Attachments;
	const original_new_attachment = Attachments.prototype.new_attachment;
	const original_attachment_uploaded = Attachments.prototype.attachment_uploaded;

	Attachments.prototype.new_attachment = function (fieldname) {
		this.typed_values = null;
		if (fieldname) return original_new_attachment.call(this, fieldname);
		this.max_reached(true);

		const dialog = new frappe.ui.Dialog({
			title: __("Attach File"),
			fields: [
				{
					fieldname: "document_type",
					fieldtype: "Link",
					label: __("Document Type"),
					options: "File Document Type",
				},
				{
					fieldname: "file_language",
					fieldtype: "Link",
					label: __("Language"),
					options: "Language",
				},
			],
			primary_action_label: __("Continue"),
			primary_action: (values) => {
				dialog.hide();
				this.typed_values = Object.fromEntries(
					Object.entries(values).filter(([, value]) => value)
				);
				original_new_attachment.call(this);
				cur_dialog?.$wrapper.one("hidden.bs.modal", () => {
					this.typed_values = null;
				});
			},
		});
		dialog.show();
	};

	Attachments.prototype.attachment_uploaded = function (attachment) {
		const values = this.typed_values;
		const result = original_attachment_uploaded.apply(this, arguments);
		if (attachment?.name && values && Object.keys(values).length) {
			frappe.db.set_value("File", attachment.name, values);
		}
		return result;
	};
})();
