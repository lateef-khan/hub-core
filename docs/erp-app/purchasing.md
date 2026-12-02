# Purchasing

`purchasing/` adds the supplier-facing half of a purchase order to the ERP: who a PO is mailed to, the
Excel that goes with it, and a "Sent" state. It adds fields and a button and changes no native field.
`required_apps` names `erpnext`, so the ERP installs first.

| Where | Field | What it is |
| --- | --- | --- |
| Contact, top section, after `email_id` | `purchase_order_email` (Select: blank, To, CC) | Marks a Contact of a supplier as a recipient of the PO email. Blank: not added automatically; the PO's own Supplier Contact still gets it unless marked CC |
| Purchase Order, top section | `sent_to_supplier_on` (Datetime), `sent_to_supplier_by` (Link User) | Read-only, not copied by Duplicate or Amend, shown only once set. "Send to supplier" fills them |
| Buying Settings, section "Purchasing" (`hub_erp_purchasing_section`) | `po_excel_template` (Attach) | The .xlsx that "Send to supplier" fills. Empty: the blank template hub_erp ships |
| Purchase Order, DocType property | `default_email_template` (the ERP's own, in Customize Form) | The Email Template whose subject and body the PO email uses. Set once, to the starting template, by `purchasing/email_template.py`. A user changes or clears it in Customize Form > Purchase Order > Default Email Template. Empty: "Send to supplier" refuses and names that place |

`purchasing/custom_fields.py` declares the fields with the purchasing settings, and
`purchasing/apply.py` makes them on `after_install` and every `bench migrate`, so a second run changes
nothing. `po_excel_template` is the last field of the one "Purchasing" section of Buying Settings.

`purchasing/email_template.py` runs after them, from the same `apply_purchasing`, and only once. It makes
one starting Email Template, "Purchase Order to Supplier" (for Purchase Order, with Jinja such as
`{{ name }}`, `{{ supplier_name }}`, `{{ transaction_date }}` and `{{ schedule_date }}`) when no Email
Template has that name, and, in the same step, sets Purchase Order's `default_email_template` to it with a
DocType-level Property Setter (`Purchase Order-main-default_email_template`, the one Customize Form
writes) when there is none. Then it records the site default `hub_erp_po_email_template_made`. From then
on it never makes the template again, even when a user renames or deletes it, and never touches the
Property Setter: a user who changes or clears the Default Email Template in Customize Form keeps that
choice. A template or a Property Setter that exists before the first run is left as it is.

**Send to supplier.** A draft Purchase Order (docstatus 0) shows the button. It saves an unsaved form
first, then calls `hub_erp.purchasing.send_to_supplier.send_to_supplier`, which:

1. works out who to mail (see "Who gets the email" below), and refuses unless the user can write the PO,
   the PO is a draft, there is someone in To, and Purchase Order has a Default Email Template (the
   message names Customize Form > Purchase Order > Default Email Template);
2. builds the Excel and attaches it to the PO as a private file;
3. renders the Default Email Template's subject and body (its HTML body when "Use HTML" is set) against the PO with
   the framework's own `get_email_template`, then mails it with `frappe.core.doctype.communication.email.make`: To and CC from step 1,
   sender = the email address of Buying Settings' Fixed Outgoing Email Account when set, else the account
   the framework picks;
4. sets `sent_to_supplier_on` and `sent_to_supplier_by` and gives the PO a new `modified`, so a form opened before the send must reload before it can save.

**Who gets the email** (`purchasing/recipients.py`) comes from the ERP's own Contacts, and the mark wins.
To is every Contact linked to the PO's supplier (a Dynamic Link to that Supplier) whose Purchase Order
email is To. CC is every such Contact whose Purchase Order email is CC. The PO's own Contact
(`contact_email`, which the ERP fills from the PO's Supplier Contact, `contact_person`) is in CC when that
Contact is marked CC, and in To otherwise. An address is listed once (case does not matter), an address in
To is never also in CC, and a Contact with no email is skipped. A Contact of another supplier is never
used. With nobody in To the send is refused: "set the PO's Supplier Contact to one not marked CC, or mark
a Contact of the supplier as To".

A PO may be sent again: the form asks first, and a second send mails again and stamps again. Editing a
sent draft is not blocked.

**The Excel** (`purchasing/po_excel.py`) is the first sheet of `po_excel_template`, or of
`public/files/po_excel_blank.xlsx`, which is also served at `/assets/hub_erp/files/po_excel_blank.xlsx`
for the owner to download and change. The builder finds the first row with a known header (within the
first 50 rows) and writes one row per PO line under it. A column is matched by its header text, trimmed,
upper or lower case. The known headers are:

| Header | Value |
| --- | --- |
| `PO`, `PO Date`, `Supplier` | The PO's name, its date, and the supplier's name |
| `Item Code`, `Item Name`, `Qty`, `UOM` | The line's, in the line's own UOM |
| `Supplier Part No` | The line's `supplier_part_no` (the ERP copies it from Item Supplier) |
| `Supplier Part Name` | Item Supplier's `supplier_part_name` for this item and supplier. Empty when that field does not exist |
| `Required By` | The line's date, else the PO's |

An unknown header stays empty. There is no price in the data the builder gets, so a template with a
`Rate` or `Amount` header gets none: the rate stays inside the ERP. A new layout is a settings change:
attach the file in Buying Settings. The template is read with the File's own `get_content`, so check
that on a site that keeps files in S3 before relying on an uploaded layout.

**States.** There is no Workflow. A draft PO with `sent_to_supplier_on` shows "Sent" and one without it
shows "Draft", in the list and on the form (`public/js/purchase_order_list.js`, loaded after the ERP's own
list script, which still answers for every submitted PO). Submitting the PO is "Confirmed".
