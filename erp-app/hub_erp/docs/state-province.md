# State / Province

Every place that asks for a state or province is a drop-down of the country's states and provinces. It shows the name (Texas) and keeps
the code (`TX`), so a state cannot be mistyped, and every record holds the same code for the same place. Country is a drop-down too
(Address's `country` is already a Link to ERPNext's Country list).

| Typed or picked | Saved |
|---|---|
| Texas, `TX`, `tx`, `US-TX` (United States) | `TX` |
| Ontario (Canada) | `ON` |
| Bayern (Germany) | `BY` |

The field stays a **Data** field that holds the code (`Address.state`), so old data, reports, imports and other apps keep working.

## The list (`state_list/`)

The list is **ISO 3166-2**, the states, provinces and other subdivisions of every country, kept in ERPNext's own **Code List** and **Common Code**
(the EDI module, "a published list of codes"):

- One Code List, `ISO 3166-2`.
- One Common Code for each subdivision: **Common Code** is the full ISO code (`US-TX`), **Title** is the name (`Texas`). Applies To stays empty.
- The saved state is the part of the code after the country and the dash. The country is the form's Country, by its ISO alpha-2 code
  (Frappe's Country `code`, `us`): the list of `US` is the Common Codes that start with `US-`, and the server joins `US` + `-` + `TX` back.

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

`after_install` and `after_migrate` call `apply_state_list`, the way ERPNext loads `uom_data.json` and Frappe loads `country_info.json`: it makes the Code List when the site
lacks it and adds the Common Codes the site lacks, in one `bulk_insert` (about 5,000 rows are too slow to save one at a time). A second run adds nothing.
It is not a fixture (a fixture overwrites on every migrate) and not a patch (a patch runs once).

## What a person sees in the Desk (`public/js/state_control.js`)

A Data field named `state`, `billing_state` or `shipping_state`, next to a Country field of the same prefix (`country`, `billing_country`, `shipping_country`, or `country_address`, which is what ERPNext's Quick Entry of a Customer, a Supplier or a Contact calls it), in a Desk form or in a Desk dialog is shown as Frappe's own Autocomplete control:

- The list is the form's country's states, shown by name, and a person finds one by typing any part of its name or its code.
- With **no country** yet, the box says "Choose the country first" and the country box takes the focus.
- **Changing the country** reads the new country's list and clears a state that is not on it. A state that is also on the new list stays.
- **Opening another record** in the same form reads that record's country's list.
- What is typed must be a row of the list. Anything else is cleared when the person leaves the box, with a message.
- An old value that is not on the list (a state typed as `Tx.` before this feature) shows as it is until the person changes it.
- A picked address (address suggestions, see [Maps](maps.md#address-suggestions-geolocationautocomplete)) sets the country first, then the state.

The Warehouse has a state and no country field, so its box lists the states of the country of System Settings.
A table row's state box lists the states of the same row's country. A box outside a form or a dialog (a list's filter row, a report's filter) stays text.

## The shop's guest card (`public/js/state_select.js`)

The guest checkout card (see [Shop](shop.md#guest-checkout-shopguest)) has the same drop-down as a plain `<select>`: the names of the country's states, the code as the value.
It is a native select on purpose, because a phone opens its own picker and a keyboard jumps to a name by its first letters. The list is read again when the guest changes the country.
A guest may leave the state empty, as before.

A website page has no Autocomplete control, so a Frappe state box on a website page gets the same `<select>` in place of its text box: Webshop's "New Address" pop-up on `/cart` and the Address web form
(`/addresses`). The text box stays, hidden, and holds the code, so Frappe reads and saves the field as before. A new country keeps a state its list has and clears one it lacks, as in the Desk.

## What the server checks (`state_list/validate.py`)

On every save, whoever saves (the Desk, the shop, Data Import, a feed, the AI), a state that changed, or whose country changed, on **Address**, **Lead**, **Opportunity**, **Tax Rule**
(`billing_state` with `billing_country`, `shipping_state` with `shipping_country`) and **Warehouse** (the site's country) is:

- changed to the code when it names exactly one row of its country's list: the code, the full ISO code or the name, in any case;
- refused when it names none, or two (a name two rows share), with a message that names the field: "State/Province: Bayern is not a state or province of United States. Choose one from the list.";
- refused when it has no country, with a message to choose the country first.

A state that did not change is left alone, so an old record with a free-text state still saves. A country with no ISO code in Frappe's Country list cannot be judged, and its state is kept as typed.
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
| Quick Entry's address (a Customer, a Supplier, a Contact) | A dialog with `state` and `country`: the same drop-down. |
| Lead and Opportunity forms | The same drop-down; `validate` check. |
| Tax Rule (`billing_state`, `shipping_state`) | The same drop-down, each with its own country; `validate` check. Tax Rule matches on the saved state, so it holds the code too. |
| Warehouse form | The same drop-down, on the site's country; `validate` check. |
| Guest checkout card (`guest_checkout.js`) | A `<select>` with the code; the server's check on save (`shop/guest/details.py` saves an Address). |
| Address suggestions (`address_autocomplete.js`, `geolocation/normalize.py`) | Fill the country first, then the state as the list's code. |
| Webshop's "New Address" pop-up on `/cart`, the Address web form (`/addresses`) | The `<select>` of `state_select.js` in place of the text box; the server's check on save. |
| A table row with a `state` and a `country` field | The same drop-down, on the row's own country. |
| Data Import, REST, the AI agent, code that saves a document | The server's check on save. |
| Frappe's Contact Us Settings (`state`) | The same drop-down in the Desk, as the form has a `country` field. Its country is plain text, not a Link, so the list shows only when that text names a Country, and the server does not check it. |
| Rust programs, Chatwoot | None writes a state. |

## Not covered

- A Data field named `state` in another app's DocType has the drop-down only with a Country field of the same prefix next to it, and gets the server's check only if it is in `state_list/validate.py`
  (`STATE_FIELDS`). Add the DocType there and in `hooks.py`.
- Old addresses keep the state as typed until a script rewrites them (see below). Lists and print formats show the code (`TX`), the usual postal form.
- A write that skips hooks (`frappe.db.set_value`, `db_set`, raw SQL) is not checked.

## Old addresses

The one-time fix of the addresses already stored is a script run by hand after a deploy, kept outside this repository. For each Address (and Lead, Opportunity, Tax Rule, Warehouse), it must read the state
and its country, find the one row of the country's list that the text names (`state_list.lookup.state_code`, which reads a name, a code or `US-TX`), save the code (without running hooks if the record is submitted or linked), and write a list of the
rows that matched no row, or two, for a person to fix. Deploy this version first, so the list is on the site.

## What was checked in ERPNext and Frappe first

| Built-in | Fits? | Why |
|---|---|---|
| Code List and Common Code (ERPNext 16, EDI module) | Used | A published list of codes with a name for each, with its own Desk screens, rights and Link, which is what this is. |
| Frappe's State field | None | Frappe has no list of states: the field is free text. |
| A Link field to a State DocType | No | A Link stores the row's name (the hash of a Common Code, or a name), not a short code, and the field type of a standard field cannot be changed. |
| A Select field with the options in Customize Form | No | One list for every country, and a Select cannot follow a field. |
| Frappe's Autocomplete control | Used, on the Data field | Shows a label and keeps a value, searches as a person types, and has a list that can change by the form. |
| `country_info.json` (Frappe) | No | It has no subdivisions. |
| ERPNext's `uom_data.json` loader pattern | Used | Insert what is missing at install and after migrate. |
