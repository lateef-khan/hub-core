# Typed attachments

Any document can hold files of different kinds, such as an owner's manual, a spec sheet and a photo on an
Item. The ERP has no kind for an attachment, so hub_erp adds one to the framework's own File record. A File already
points at its document with `attached_to_doctype`, `attached_to_name` and `attached_to_field`
(`frappe/core/doctype/file/file.json`), and the form sidebar lists a document's files by the first two
(`frappe.desk.form.load.get_attachments`). So this works for every DocType, and no new record links a file to
a document. `apply_typed_attachments` runs on every install and migrate; a second run saves nothing.

- File `document_type`: a Link to `File Document Type`. It is a list column and a list filter.
- File `file_language`: a Link to the framework's Language, labelled Language. It is a list filter. Blank means the file
  is not in one language. It is not named `language` because the framework fills a new record's field of that name from
  the user's language default, so every new File would say `en`.
- `File Document Type` (module Hub ERP) is the list of kinds. Its name is the kind. System Manager has full
  rights, a Desk User may read, add and rename a kind. Website users cannot read it. A site starts with Owner manual,
  Service manual, Spec sheet, Photo, Drawing, Certificate, Safety data sheet, Contract and Proof of purchase (the
  receipt the Register dialog attaches), made once: a kind staff delete or rename is not made again. A site made
  before the last four gets only those four, once; a site that has the first eight gets only Proof of purchase.
  Add a kind in the list, or with the "+ Create a new File Document Type" row of the `document_type` field.
- The form sidebar's "Attach File" opens a small dialog first, with Document Type and Language, then the framework's
  own uploader. Both are optional. Each file the uploader saves gets the two values (written to the File right
  after it is saved, because the framework's upload call keeps only the fields it knows). Several files picked at
  once all get the same two values. A file attached to an Attach field, or dropped on the form, skips the
  dialog; open its File record to set the kind.
- Find files by kind with the File list: filter by Document Type, Language, or Attached To Doctype.

The kinds are internal. Nothing lists them on the website and nothing is shown to a web visitor. A company's
own kinds go in the list as data, not in this app.

Field Service (see [Service: Field Service](service/field-service.md#a-contractors-field-service)) attaches the photos a contractor adds to a job as private Files of the kind Photo.
