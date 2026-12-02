# State / Province

Every place that asks for a state or province is a drop-down of the country's states and provinces. It shows the name (Texas) and keeps
the code (`TX`), so a state cannot be mistyped, and every record holds the same code for the same place. Country is a drop-down too
(Address's `country` is already a Link to ERP's Country list).

| Typed or picked | Saved |
|---|---|
| Texas, `TX`, `tx`, `US-TX` (United States) | `TX` |
| Ontario (Canada) | `ON` |
| Bayern (Germany) | `BY` |

The field stays a **Data** field that holds the code (`Address.state`), so old data, reports, imports and other apps keep working.

## The list (`state_list/`)

The list is **ISO 3166-2**, the states, provinces and other subdivisions of every country, kept in the ERP's **Code List** and **Common Code**
(the EDI module, "a published list of codes"):

- One Code List, `ISO 3166-2`.
- One Common Code for each subdivision: **Common Code** is the full ISO code (`US-TX`), **Title** is the name (`Texas`). Applies To stays empty.
- The saved state is the part of the code after the country and the dash. The country is the form's Country, by its ISO alpha-2 code
  (framework's Country `code`, `us`): the list of `US` is the Common Codes that start with `US-`, and the server joins `US` + `-` + `TX` back.

The rule "typed state to its code" lives in one place: `state_list.lookup.state_code(country_code, typed)`. It gives the code, blank for a blank
text, or None when the country's list has no one row for it. The save check, the address suggestions and the tax request (`tax_service/request_builder.py`)
all call it, and the last two keep the text as typed on None.

Staff can read and edit the rows in the Desk (Code List > ISO 3166-2). A row that staff edit is kept as edited. A row that staff delete
comes back on the next migrate, because the loader adds every row of the file that the site lacks.

### Where the data comes from

`state_list/data/iso_3166_2.json` is the `iso_3166-2.json` file of the Debian **iso-codes** package
(<https://salsa.debian.org/iso-codes-team/iso-codes>), version **4.20.1** (5,046 subdivisions), released under LGPL-2.1-or-later. It follows the
ISO 3166-2 standard and is maintained as ISO changes. Hub Core ships a copy as data and does not link its code.

To refresh it, follow the steps at the top of `state_list/refresh_data.py`: download the file of a newer release, run the script, commit the new
data file. The next migrate of each site adds the rows it lacks. It does not change or delete any row a site has, so a code that ISO renames
or drops stays on the sites that already have it, and a name change needs a hand edit of the Common Code (or a one-off script).

### The loader (`state_list/load.py`)

`after_install` and `after_migrate` call `apply_state_list`, the way ERP loads `uom_data.json` and framework loads `country_info.json`: it makes the Code List when the site
lacks it and adds the Common Codes the site lacks, in one `bulk_insert` (about 5,000 rows are too slow to save one at a time). A second run adds nothing.
It is not a fixture (a fixture overwrites on every migrate) and not a patch (a patch runs once).

## How a box gets the drop-down

One short list decides which boxes are state boxes: `hub_erp_state_fields` in `hooks.py`, read by `state_list/fields.py`. Each row is a DocType, its state field and
where that state's country comes from:

```python
hub_erp_state_fields = {
	"Address": {"state": "country"},
	"Tax Rule": {"billing_state": "billing_country", "shipping_state": "shipping_country"},
	"Warehouse": {"state": "System Settings"},
}
```

The country is a field of the same document (the form's own, or the same table row's when the DocType is a table), or `System Settings` for the site's
country. Nothing is found by a field's name: a box that is not on the list stays text, whatever its name.

The framework's hooks carry the list to each place, and each place calls one shared helper:

| Place | Wiring | Helper |
|---|---|---|
| A Desk form of a listed DocType | The list reaches the browser in the boot (`boot_session`, `frappe.boot.hub_state_fields`). `public/js/state_forms.js` (`app_include_js`) registers a form script for each listed DocType with `frappe.ui.form.on`, which turns the boxes in `setup`, before the form is drawn | `hub_erp.state_box.use(layout, field, country)` (`public/js/state_box.js`) |
| The form of a table row of a listed table DocType | The same script, in the row's `form_render` | The same |
| A Quick Entry dialog | One override of framework's `QuickEntryForm.render_dialog` in `state_forms.js`: the listed boxes of the dialog's DocType, and the `state` of ERP's Quick Entry of a Customer, a Supplier or a Contact, whose country box is `country_address` | The same |
| The Address web form (`/address`) | `webform_include_js` for Address: `public/js/address_web_form.js` | `hub_erp.state_select.box(state, country)` (`public/js/state_select.js`) |
| Webshop's "New Address" pop-up on `/cart` | `public/js/cart_address_state.js` (`web_include_js`), when the pop-up shows | The same |
| The shop's guest card | `guest_checkout.js` | `hub_erp.state_select.attach($state, $country)` |
| The save, whoever saves | `doc_events` `validate` for each listed DocType, made from the list in `hooks.py` | `state_list/validate.py` reads the same list |

The Desk helper finds the box's country itself, from the list's row: the field of the same form, of the same table row or of the same dialog, or the country of
System Settings. It listens to that country's changes itself (framework's `frappe.model.on` in a form, the country box's `onchange` in a dialog), so a form needs no
wiring of its own.

### Adding a box

Another app (a company app, or any app installed after hub_erp) adds its own rows under the same key in its own `hooks.py`, and the save check for its
DocTypes in its own `doc_events`:

```python
hub_erp_state_fields = {"Delivery Stop": {"state": "country"}}
doc_events = {"Delivery Stop": {"validate": "hub_erp.state_list.validate.check_states"}}
```

Framework gathers the key from every app in install order, so for the same DocType and field the last installed app's country wins, as with the other company
hooks ([Company hooks](company-hooks.md)). A blank country takes a row out: `{"Warehouse": {"state": ""}}`. A box added by a Custom Field is added the same
way. The Desk reads the list at the next page load; a migrate clears the cached boot.

### The scan for forgotten boxes (`state_list/scan.py`)

The scan is a warning only, and it never turns a box into a drop-down. The live test `state_list/__tests__/test_live_state_boxes.py` reads every DocType's meta,
standard and custom fields, and fails when it finds a Data field whose name is `state`, `province` or `region`, or ends in `_state`, `_province` or `_region`, that
is neither on the list nor on the skip list `NOT_STATES` in `state_list/scan.py`. It also fails when a listed box is not a Data field of its DocType, when its
country field is missing, or when a listed DocType that is not a table has no save check. Run it on a bench or a test site
(`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.state_list.__tests__.test_live_state_boxes

A field that is a state or province goes on the list. A field whose name only looks like one (framework's `Token Cache.state` is an OAuth state) goes on
`NOT_STATES`, as `(DocType, field)` with the reason:

```python
NOT_STATES = {("Token Cache", "state"): "the OAuth state of a sign-in, not a place"}
```

## What a person sees in the Desk (`public/js/state_box.js`)

A box on the list, in a Desk form, a table row's form or a Quick Entry dialog, is shown as the framework's Autocomplete control:

- The list is the form's country's states, shown by name, and a person finds one by typing any part of its name or its code.
- With **no country** yet, the box says "Choose the country first" and the country box takes the focus.
- **Changing the country** reads the new country's list and clears a state that is not on it. A state that is also on the new list stays.
- An **empty list** (a country text that names no Country, as Contact Us Settings may have, or a country with no subdivisions) does not judge:
  the box keeps what is typed, and the server's check on save decides.
- **Opening another record** in the same form reads that record's country's list.
- What is typed must be a row of a non-empty list. Anything else is cleared when the person leaves the box, with a message.
- An old value that is not on the list (a state typed as `Tx.` before this feature) shows as it is until the person changes it.
- A picked address (address suggestions, see [Maps](maps.md#address-suggestions-geolocationautocomplete)) sets the country first, then the state.

The Warehouse has a state and no country field, so its box lists the states of the country of System Settings.
A table row's state box lists the states of the same row's country. A box outside a form or a dialog (a list's filter row, a report's filter) stays text.

## The shop's guest card (`public/js/state_select.js`)

The guest checkout card (see [Shop](shop/guest-checkout/index.md)) has the same drop-down as a plain `<select>`: the names of the country's states, the code as the value.
It is a native select on purpose, because a phone opens its own picker and a keyboard jumps to a name by its first letters. The list is read again when the guest changes the country.
A guest may leave the state empty, as before.

A website page has no Autocomplete control, so the framework state boxes of the website get the same `<select>` in place of their text box: Webshop's "New Address" pop-up on `/cart` and the Address web form
(`/address`), each wired by name (see [How a box gets the drop-down](#how-a-box-gets-the-drop-down)). The text box stays, hidden, and holds the code, so framework reads and saves the field as before. A new country keeps a state its list has and clears one it lacks, as in the Desk.

## What the server checks (`state_list/validate.py`)

On every save, whoever saves (the Desk, the shop, Data Import, a feed, the AI), a state that changed, or whose country changed, on each DocType of the list (**Address**, **Lead**, **Opportunity**, **Tax Rule**
with `billing_state` with `billing_country` and `shipping_state` with `shipping_country`, **Warehouse** on the site's country, **Contact Us Settings**) is:

- changed to the code when it names exactly one row of its country's list: the code, the full ISO code or the name, in any case;
- refused when it names none, or two (a name two rows share), with a message that names the field: "State/Province: Bayern is not a state or province of United States. Choose one from the list.";
- refused when it has no country, with a message to choose the country first.

A state that did not change is left alone, so an old record with a free-text state still saves. A country with no ISO code in framework's Country list cannot be judged, and its state is kept as typed.
A country with no subdivisions in the list refuses any state; leave the state empty for it.

`hub_erp.state_list.api.states(country)` (a GET, open to a guest because the list is public reference data, rate limited) gives `[{"value": "TX", "label": "Texas"}, ...]` in name order. Both
drop-downs read it.

## Address suggestions (`geolocation/normalize.py`)

The address services answer with a state as a name or a code. The cleaner now turns it into the list's code for **every** country (`Texas` is `TX`, `Brandenburg` is `BB`), where it used to do so for the US only,
by a table of its own. A state the list has no one row for is kept as the service gave it, and the form's check then asks the person to choose one.

## Where a state is typed or set

| Place | What was done |
|---|---|
| Address form (Desk) | The State box is the drop-down; `validate` check on save. |
| Quick Entry's address (a Customer, a Supplier, a Contact) | A dialog with `state` and `country_address`: the same drop-down. |
| Lead and Opportunity forms | The same drop-down; `validate` check. |
| Tax Rule (`billing_state`, `shipping_state`) | The same drop-down, each with its own country; `validate` check. Tax Rule matches on the saved state, so it holds the code too. |
| Warehouse form | The same drop-down, on the site's country; `validate` check. |
| Guest checkout card (`guest_checkout.js`) | A `<select>` with the code; the server's check on save (`shop/guest/details.py` saves an Address). |
| Address suggestions (`address_autocomplete.js`, `geolocation/normalize.py`) | Fill the country first, then the state as the list's code. |
| Webshop's "New Address" pop-up on `/cart`, the Address web form (`/address`) | The `<select>` of `state_select.js` in place of the text box; the server's check on save. |
| A table row of a listed table DocType | The same drop-down in the row's form, on the row's own country. No table of framework or ERP has a state today. |
| Data Import, REST, the AI agent, code that saves a document | The server's check on save. |
| framework's Contact Us Settings (`state`) | The same drop-down in the Desk; `validate` check. Its country is plain text, not a Link, so the list shows, and the check judges, only when that text names a Country; any other text keeps the state as typed. |
| Rust programs, Chatwoot | None writes a state. |

## Not covered

- A box that is not on the list (`hub_erp_state_fields`) is text, in the Desk and on the server, whatever its name. Another app adds its own (see
  [Adding a box](#adding-a-box)); the live scan names a forgotten one.
- A website page other than `/cart`'s New Address pop-up, the Address web form and the guest card has no drop-down; the save check still judges what it saves.
- A table row's box is a drop-down in the row's form, not in the grid's own cells, and the save check does not reach table rows: framework runs no `validate`
  hook on a row.
- Old addresses keep the state as typed until a script rewrites them (see below). Lists and print formats show the code (`TX`), the usual postal form.
- A write that skips hooks (`frappe.db.set_value`, `db_set`, raw SQL) is not checked.

## Old addresses

The one-time fix of the addresses already stored is a script run by hand after a deploy, kept outside this repository. For each record of a DocType of the list (Address, Lead, Opportunity, Tax Rule, Warehouse), it must read the state
and its country, find the one row of the country's list that the text names (`state_list.lookup.state_code`, which reads a name, a code or `US-TX`), save the code (without running hooks if the record is submitted or linked), and write a list of the
rows that matched no row, or two, for a person to fix. Deploy this version first, so the list is on the site.

## What was checked in ERP and framework first

| Built-in | Fits? | Why |
|---|---|---|
| Code List and Common Code (ERP 16, EDI module) | Used | A published list of codes with a name for each, with its own Desk screens, rights and Link, which is what this is. |
| framework's State field | None | framework has no list of states: the field is free text. |
| A Link field to a State DocType | No | A Link stores the row's name (the hash of a Common Code, or a name), not a short code, and the field type of a standard field cannot be changed. |
| A Select field with the options in Customize Form | No | One list for every country, and a Select cannot follow a field. |
| framework's Autocomplete control | Used, on the Data field | Shows a label and keeps a value, searches as a person types, and has a list that can change by the form. |
| `country_info.json` (framework) | No | It has no subdivisions. |
| ERP's `uom_data.json` loader pattern | Used | Insert what is missing at install and after migrate. |
| A custom key in `hooks.py`, read with `frappe.get_hooks` | Used, for the list of boxes | The way Hub Core's other company hooks let another app add rows; framework gathers it from every app. |
| `doc_events` | Used, made from the list | The save check of each listed DocType. |
| `boot_session` | Used | Carries the list to the Desk, as the tree picker's list of trees. |
| `frappe.ui.form.on` from an `app_include_js` script | Used | Registers one form script for each listed DocType, read from the boot, so another app's row needs no script of its own. |
| `doctype_js` | No | It names a script file for a DocType, and the file cannot tell which DocType loaded it, so each DocType would need its own small file and a second line beside its row. |
| `frappe.ui.form.QuickEntryForm` | Used, one override of `render_dialog` | ERP's Customer, Supplier and Contact Quick Entry build on it. |
| `webform_include_js` | Used, for Address | framework adds the script to the Address web form's own. |
| A Property Setter that makes the field an Autocomplete | No | It changes the field everywhere (list filters, reports, imports), and an Autocomplete's options are one list, not one for each country. |
