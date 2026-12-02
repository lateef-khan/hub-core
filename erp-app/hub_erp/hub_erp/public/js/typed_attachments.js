// License: MIT
// Typed attachments: the form sidebar's "Attach File" first asks what kind of file it is and what language
// it is in, then opens the framework's own uploader. Each file the uploader saves gets those two values on its File
// record (`document_type` and `file_language`, made by typed_attachments/apply.py). Loaded by `app_include_js`
// (hooks.py). It patches the framework at run time and changes no framework file.
//
// The framework's upload call saves only the fields it knows, so the values are written to the File right after it
// is saved. Both are optional: Continue with nothing picked attaches a plain file. A file attached to an
// Attach field, or dropped onto the form, skips the dialog; set its type on the File record.
//
// The values go only to the uploader that Continue opens: while `new_attachment` builds it, `FileUploader`
// is swapped for a subclass that writes them after each saved file, then put back. Nothing is kept on the
// form, so a later drop or another document never gets them.
//
// This leans on `frappe.ui.form.Attachments.new_attachment` building `frappe.ui.FileUploader` with an
// `on_success` (the framework version 16, public/js/frappe/form/sidebar/attachments.js). When the framework is upgraded, attach a
// file from a form's sidebar and check the dialog shows and the File gets its type.
(() => {
	const Attachments = frappe.ui.form.Attachments;
	const original_new_attachment = Attachments.prototype.new_attachment;

	Attachments.prototype.new_attachment = function (fieldname) {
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
				const typed_values = Object.fromEntries(
					Object.entries(values).filter(([, value]) => value)
				);
				if (!Object.keys(typed_values).length) return original_new_attachment.call(this);

				const FileUploader = frappe.ui.FileUploader;
				frappe.ui.FileUploader = class extends FileUploader {
					constructor(opts = {}) {
						const on_success = opts.on_success;
						super({
							...opts,
							on_success: (file_doc, ...rest) => {
								on_success?.(file_doc, ...rest);
								if (file_doc?.name) {
									hub_erp.data.act(
										"frappe.client.set_value",
										{ doctype: "File", name: file_doc.name, fieldname: typed_values },
										{ clears: ["File"] }
									);
								}
							},
						});
					}
				};
				try {
					original_new_attachment.call(this);
				} finally {
					frappe.ui.FileUploader = FileUploader;
				}
			},
		});
		dialog.show();
	};
})();
