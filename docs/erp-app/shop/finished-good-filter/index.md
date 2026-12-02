# Finished good filter (`shop/finished_good_filter.py`)

The box on the left of the product list: a tree of finished goods. The levels are the company's choice (for example
Brand > Type > Model, or Item Group alone). A visitor opens a group, then the next, and ticks the finished goods they own. The list shows the parts that fit the ticked finished goods, the search box above the list
searches inside them, and with nothing ticked the list is every part. The list is always paged (Webshop's 24 a page),
and the box opens one level at a time (a page of 50 finished goods at the last level), so nothing loads whole.
The tick is kept in the address (`?field_filters={"finished_good": ["FG-001"]}`), so refresh, back and a shared link keep it.

The address key is `finished_good`.

Every word a shopper sees in the box, on a part's page and on the drawing page goes through `_()` or `__()`, so a company sets its own words (for example "machine" for "finished good") in the ERP's Translation list, and the box title in the settings.
On a public page the framework leaves the dictionary `__()` reads empty, so the first script of `web_include_js` is a page, `/shop_script_messages.js` (`www/shop_script_messages.js`, and `shop/script_messages.py`), that fills it for the visitor's language with the translated strings of the scripts after it. A new `__()` in one of those scripts needs nothing more.

**The page: Shop Finished Good Filter Settings** (System Manager; Setup > Settings > Shop Finished Good Filter). Tick **Enabled**, then fill:

| Field | What it is |
| --- | --- |
| Title | The title of the box |
| Levels | A table of Item fields, top to bottom, for example Brand, then Item Group. The finished good is the last level |
| Finished good filters | These say which Items are finished goods. They are in the framework's own filter format, the one a list view and a Number Card save: a JSON list of `[doctype, fieldname, operator, value]`. **Set filters** opens the framework's filter picker on Item. Every filter must pass. Any operator of the picker works. **descendants of (inclusive)** on a field that links to a tree, such as Item Group, takes the group and every group under it, at any depth. Shop Catalog Settings keeps its filters the same way |

Saving refuses a level that Item does not have or names twice, and filters that are not a list of filters, that read a field Item does not have, or that Item cannot run. With no filter, saving warns that every Item with a default BOM is a finished good. Enabled with no level is refused. No deploy is needed to change a brand.

A company app that wants a filter writes this page. It sets `enabled`, `title`, `levels` and `filters` (a JSON text of the list) and saves the page, so the checks above run.

Not enabled: the shop has no finished good filter. The page is Webshop's own and nothing is drawn. The
script still loads, but it changes nothing: the search box keeps Webshop's drop-down of ten parts, the paging is
Webshop's Prev and Next with no count, and the listing call answers what Webshop answers (with the exact-code-first
order of `shop/search.py`).


**Checking it on a site.** `shop/__tests__/test_live_finished_good_filter.py` makes finished goods, a disabled finished good, an older
BOM and published parts, and checks the tree, the parts of a finished good, the "fits" list and Webshop's listing call with
a pick: `bench --site erp run-tests --module hub_erp.shop.__tests__.test_live_finished_good_filter`.

- [How the finished good filter works](how-it-works.md): what a finished good is, the listing call, the
  guest-callable methods and the indexes
- [The finished good filter's script](script.md): the box, the scrolling product list, and what a Webshop update
  can break
