# Phone numbers

Every phone number in ERPNext is saved in one form, `+<country code>-<national number>`, for example `+1-5125550142`, however a person typed it.
The data, the display and the search all see that one form, so a search reads a number one way.

| Typed | Saved |
|---|---|
| `(512) 555-0142`, `512.555.0142`, `5125550142`, `1 512 555 0142`, `+1 512 555 0142` | `+1-5125550142` |
| `011 44 20 7946 0958`, `+44 20 7946 0958` | `+44-2079460958` |
| `512-555-0142 x204` | `+1-5125550142,204` |

- **The rules are Google's** (libphonenumber), through the Python `phonenumbers` library that Frappe already depends on. Frappe uses it only to check a number, never to
  rewrite one. `shared/phone.py` has the two functions: `normalize(text, region)` and `home_region()`.
- **A number typed with no country code is read in the country of System Settings** (`country`; the United States on the shop's site). Nobody types a country code for
  a number in their own country. A site with no country reads a number only when it has its `+`.
- **The form is Frappe's own Phone field form** (`"<isd>-" + <number>`, `frappe/public/js/frappe/form/controls/phone.js`), not plain E.164 (`+15125550142`). The
  reason is search: Global Search reads `+1-5125550142` as the words `+1` and `5125550142`, so a search for `5125550142` or `512555` finds it. E.164 is one
  `replace("-", "")` away, and a later switch of a field to Frappe's Phone type needs no data change.
- **An extension follows a comma** (`,204`), the dial-pause sign that Frappe's own pattern for a Data field with the option Phone accepts.

## One hook for every DocType (`phone/hook.py`)

A `doc_events` `"*"` `before_validate` hook rewrites every phone field of every DocType, so no DocType needs a hook of its own. A field is a phone when
Frappe marks it so: the type **Phone**, or the type **Data** with the option **Phone** (Contact's phone rows, Address, Lead, Opportunity, Employee, User, Company...), on the
document and on each of its child rows. The field list comes from the DocType's cached meta (one pass over its fields, no database read), so a DocType with no
phone field costs almost nothing. It runs after the Workflow guard's `before_validate` hook, which compares what the user sent with the saved record.

`before_validate` runs on every save path (the Desk form, the REST API, Data Import, the shop, code that calls `doc.save()`), before Frappe's own field checks. Frappe's own
check of the type Phone (`validate_phone_number_with_country_code`) still runs after it, and accepts the saved form.

### A number that is not valid

`555-0142` (no area code), a UK number typed without its code, `+1 (999) 555-0142` (999 is no area code) and the like are not valid numbers. What happens depends on who typed them:

- **A person typed it: the save is refused** with "Not a valid phone number", naming the number and asking for the country code. A person is:
  - a save from the Desk form (`frappe.form_dict.cmd` is `frappe.desk.form.save.savedocs`, the command Frappe's form sends), and
  - a call of the shop's checkout (`cmd` starts with `webshop.`, or with `hub_erp.shop.` for the guest checkout).
- **Anything else keeps the number as typed**, and it can be found for clean-up: a feed, a REST call, an app's code, a background job, **Data Import**
  (`frappe.flags.in_import`), a patch, an install and a migrate (Frappe's own flags). Nothing is lost and no import row fails. A rewritten number always has the shape `+<digits>-<digits>`, so the
  numbers to fix are a list filter, `phone` not like `+%-%`, on the DocType's list (for Contact Phone, a report on the table).

The signal is the request's command, with Frappe's flags for the bulk paths first, because nothing in Frappe says "a person typed this". A save through `frappe.client.save`
(Quick Entry, an edit in a list) is a person's too, but an integration calls the same command, so it keeps a bad number as typed.

Only a number whose text changed is refused. A person who saves a record that holds an old bad number is not stopped by a number they did not touch; a valid
old number in another form is rewritten on that save.

### The number written on a Contact itself

A Contact keeps its numbers in the rows of its phone table, and its own `mobile_no` and `phone` are copies of the rows marked primary. Frappe's `Contact.validate` copies the primary row
into them, and **blanks both when the Contact has no rows**. So a number written straight on `mobile_no`, as the shop's guest checkout does
(`webshop...cart.update_party`), was lost on save. `keep_primary_numbers`, a Contact `before_validate` hook that runs before the one above, puts a new or changed `mobile_no` or `phone`
into a row of the phone table with the primary flag (a row that has the number in another form gets the flag instead, and the flag leaves the row that had it). A value that
did not change is left alone, so a person who deletes a row in the form does not get it back from the old copy.

## What a person sees in the Desk (`public/js/phone_control.js`)

In a Desk form, every **Data** field with the option **Phone** is shown as Frappe's own Phone control: the flag, the country picker, set to the country of System Settings,
and the number box. It includes the phone rows of a table. The field type stays Data, so no stored value, import or report changes, and no new picker was written: the script only
asks Frappe's `make_control` for `ControlPhone` in place of `ControlData`. A box outside a form (the list's filter row, a dialog) stays as it is, since a filter is text to match.

Limits of Frappe's control that remain: it joins what a person types to the country's code with a dash and splits a saved value at its dash, so an old number typed as `(512) 555-0142`
shows as `0142` until the clean-up (below) rewrites it; and it loads the flags from `flagcdn.com`.

## Search

[Customer 360](service/customer-360.md) and [the front door](service/front-door.md) read the one form: a whole number by an exact match on `Contact Phone.phone` (a `search_index`
Property Setter, `service/phone_index.py`), the start of a number through Global Search (an `in_global_search` Property Setter on the same field, `service/desk/search.py`). No hidden
field is kept. Both Property Setters are made once on every install and migrate, so a company that changes one in Customize Form keeps its choice.

## What was checked in ERPNext and Frappe first

| Built-in | Fits? | Why |
|---|---|---|
| `phonenumbers` (Frappe's dependency) | Used | It parses every way of typing a number and knows each country's rules. |
| The type **Phone** | No | The field type of a standard field cannot be changed (Customize Form refuses Data to Phone), and its server check refuses every number without a `+`, which breaks Data Import. Its control does not clean what is typed. Its control is used, on the Data field. |
| `validate_phone_number_with_country_code` | No, as it is | It checks and never rewrites, and it has no default country. The saved form passes it. |
| CRM app's `parse_phone_number` | No | Its default country is India, and it is the CRM app's private code. |
| Contact's phone rows and `set_primary` | Kept | The rows stay the one store of a contact's numbers. |
| Global Search (FULLTEXT index) | Used | It finds the saved form by its national number and by its start. |
| `frappe.get_system_settings("country")`, the Country DocType | Used | The home country, with no new setting and no country in the code. |

## Not covered

- `Customer.mobile_no` is a Read Only field with the option Mobile, not a phone field. It is fetched from the primary contact's `mobile_no`, which the hook has cleaned.
- A write that skips hooks (`frappe.db.set_value`, `db_set`, raw SQL) is not cleaned. Write through `doc.save()` / `doc.insert()`, or call `normalize` first.
- A Data field's value is at most 20 characters for Frappe's own pattern check, so a number with a long extension can be refused by Frappe, not by this hook.
- A site that never ran the clean-up keeps old numbers as they were typed until each record is saved.

## Old numbers

The one-time clean-up (rewriting the numbers already stored, copying the clean `mobile_no` into each Customer, dropping the old hidden field `phone_digits` that earlier versions made on Customer and
Contact, and rebuilding the Global Search entries of Contact and Customer) is a script run by hand after a deploy, kept outside this repository. Deploy this version first: a site that has the
old code makes `phone_digits` again on every migrate.

## Checking it on a site

`phone/__tests__/test_hook.py`, `shared/__tests__/test_phone.py` and `public/js/__tests__/phone_control.test.js` run without a site. On a site
(`erp-app/test-site/test-site.sh start <name> erp-app/hub_erp`): open a Contact, add a row, type `(512) 555-0142`, and save; the row shows `+1-5125550142`, and Ctrl+K finds the contact by `5125550142`
and by `512555`. Type `555-0142` and save: it is refused.
