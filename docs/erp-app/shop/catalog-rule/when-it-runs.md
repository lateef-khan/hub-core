# The catalog rule's warehouse, and when it runs

**Why the Website Warehouse.** With *Show Stock Availability* on and *Allow items not in stock* off (Webshop
Settings), Webshop reads the stock of the Website Item's own `website_warehouse`. A Website Item with none reads "Out of
stock", and its page has no **Add to Cart**, whatever is on hand. Set the Website Warehouse once here, instead of on
every Website Item. The rule fills it only when the Website Item is marked and has none: a warehouse that is already
there stays, and a Website Item that a person made is never touched. It fills it on save and on **Publish now**, so
after you set the field, press **Publish now** to fill the Website Items the rule made before. Its message counts
them as "warehouse set".

Webshop already unpublishes the Website Item of an Item that is disabled, and publishes it again when the Item is
enabled (`webshop/webshop/crud_events/item/update_website_item.py`), whatever the rule says. The rule's own hook runs
after Webshop's, so a marked Website Item whose Item is enabled again out of the rule is unpublished again.

When it runs:

- **Item saved** (hook `on_update` on Item): the one Item is brought to the rule. A person who moves an Item out of a
  listed group unpublishes its Website Item (the record stays); a new Item in a listed group is listed. A part with a
  BOM filter is tested against the BOMs it is on, so it reads little. The BOMs and the parent Items are read when the
  part is saved or on "Publish now": a change to a BOM, or to an Item that a BOM filter matches (a machine that
  changes brand), reaches its parts at the next of those two.
- **Item Price saved or deleted** (hooks `on_update` and `after_delete` on Item Price): only for a price in the
  Price List of Webshop Settings, and only while the rule is on. With the price box ticked, a first price lists the
  Item, and a price set to zero or deleted unpublishes it. A price that starts or ends on a date has no save on that
  day, so the Item changes on the next save or "Publish now".
- **Publish now** (the button on the settings, a background job on the long queue): every Item, with a count of
  Website Items published (made or published again), unpublished, and given the Website Warehouse (a marked Website
  Item that had none and needed nothing else). It commits every 100 Items, so a stopped run
  keeps its progress and the next run finishes it; a second run changes nothing. An Item that fails is rolled back,
  goes to the Error Log and is counted, and the run goes on to the next Item. The settings must be saved first: the
  job reads the saved rule. The counts go in a message to the person who pressed the button. With a failed Item, the
  message is an orange warning that says how many failed. A run of 200 Items took 3 seconds on a test site, so a shop
  of 10,000 parts takes a few minutes.

A failure in the save hooks goes to the Error Log and never stops a person saving an Item or a price. Nothing runs
during an install, a migrate or a patch. The rule does not change what Webshop does with the Item Group's own "Show in
Website" box. It does not change the shop's own filters either, which are Webshop's, and the finished good filter (see
"Finished good filter") is its own change.

A row whose Item Groups are all gone from the site takes no Item, and does not turn the rule off.

**Checking it on a site.** `shop/__tests__/test_live_catalog_rule.py` makes groups, Items, brands, machines with a BOM
and prices, and checks the rows, both filters, the price check, the settings' refusals and the job's message:
`bench --site erp run-tests --module hub_erp.shop.__tests__.test_live_catalog_rule`.
