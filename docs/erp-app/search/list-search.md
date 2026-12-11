# List search: one box on a list

A list whose DocType a company app names in `hub_erp_list_search_box` and Global Search Settings turn on has one search box in
place of its filter row. Any other list stays as the framework shows it, with its filter row. The box is empty: no
placeholder and no hint. The **Filter** button, its count and its **x** stay, and every filter goes to it.

## What a person sees

- Type 3 characters or more. The box asks 300 ms after the last key, or at once on Enter (`hub_erp.search.box`, see
  [Who asks the engine](who-asks.md)).
- The list shows the documents the text finds, next to the filters of the **Filter** button.
- Under each found row, one line says what found it: **Matched** and the value of the row, or **via** a DocType and the
  name of the document that points at the row, as a link to it. A row found more ways shows two and "+n more". The line makes
  the row taller; that is safe, as the framework draws only the rows on screen from 2,000 rows on, and a search finds 500 at most.
- The found names are not written into the page's address, so a reload shows the whole list.
- When the search stops at its cap, a note above the list says "Too many matches. Add a word or a number."
- When nothing is found, the list says so: a word is found from its start, and a new record's words can take up to 15
  minutes (Global Search syncs its queue every 15 minutes).
- **x** (clear all filters) empties the box too.

## How it finds

`hub_erp.search.list_search.find(doctype, text)` gives `{names, why, too_many}`.

1. **One read of Global Search** for the list's DocType and each DocType that points at it, with every word of the text
   (`engine.asked_words`, see [How a search finds](how-it-finds.md)). The read has no order and stops at 500 rows or 1 s
   (`SET STATEMENT max_statement_time=1`), whichever comes first.
2. **The list's own documents:** its rows of that read, and the documents whose name starts with the text (the primary key,
   50 at most).
3. **One step inward.** The DocTypes that point at the list are found from the field lists (meta), never by hand: each
   DocType Global Search Settings turn on that the caller may read, with a Link field to the list's DocType or a Dynamic
   Link field, on the document or on a row of one of its child tables. A Dynamic Link counts only when its type field
   names the list's DocType. Each found document of such a DocType gives the document it points at.
4. Every DocType is read with the caller's rights, and the found names are read once more with them, so no name the caller
   may not read leaves the server. A child row is read with the rights of its parent, which was read with the caller's.

**The caps.** At 500 documents found, the search stops and says "too many". Past 1 s, Global Search gives nothing, so no row
is found by its words; the start of a name still finds. Both give the note.

It uses only what Global Search Settings turn on: no new index and no new setting. A DocType an admin turns on later is
searched, and followed inward, with no code.

## What it does not do

- The middle of a word is not found: Global Search's index matches a word from its start.
- A word under 4 letters is left out of the read (`ft_min_word_len`), unless the text has no longer word.
- Only one step: a Serial No that names a customer finds the Customer, but it does not find a Sales Order of that
  customer. A serial no on the Sales Order list finds nothing when no Sales Order points at it.

## A phone number

Every number is stored in one form, `+1-5125550142` ([Phone numbers](../phone.md)), and Global Search holds it as the
words `1` and `5125550142`. Text with no letter that is a valid number, typed any way (`(512) 555-0142`, `5125550142`,
Chatwoot's `+15125550142`; with no country code it is read in the country of System Settings), is asked as its national
number, `5125550142`. Any other text is asked as typed, so the start of a number, 4 digits or more (`512555`), finds every
number that starts with it. The end of a number (`0142`) finds nothing. A Contact found is followed like any other
document: through its links to the Customer, or to any list it links to.

A new or changed number shows within 15 minutes: Global Search syncs its queue every 15 minutes.

## The hook

It goes in a company app's `hooks.py`. No DocType field, setting or Property Setter.

- **`hub_erp_list_search_box`**: the DocTypes whose list gets the box. Hub Core names none, so with no company app
  naming a DocType every list is as the framework shows it. A name that Global Search Settings do not turn on has no box.

  ```python
  hub_erp_list_search_box = ["Customer", "Sales Order"]
  ```

  `list_search.lists_with_box()` reads it with `frappe.get_hooks`, which merges the lists of every app. The boot gives the lists with the box to the page
  (`frappe.boot.hub_erp_search.lists`, `search/boot.py`).

## The code

| Part | Is |
| --- | --- |
| `search/list_search.py` | `find`, `lists_with_box`, the read of Global Search and the step inward |
| `search/boot.py` | `lists` and `list_min_chars` in the boot |
| `public/js/search/list_search.js` | The box: it wraps the framework's `ListView.setup_filter_area`, sends every filter to the **Filter** button, and adds the found names to the list's filters |
| `public/css/list_search.css` | Hides the filter row's own boxes |
| `frontend/src/pages/list_search_why/` | The line of what found each row, with the framework's UI kit (`Badge`). One app fills every row's line; each new draw of the rows takes the app before it down |
