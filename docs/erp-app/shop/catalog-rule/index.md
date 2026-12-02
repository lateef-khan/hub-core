# The catalog rule (`shop/catalog_rule.py`)

Webshop lists an Item when it has a published Website Item, and nothing makes one except a person. The catalog rule
makes and publishes them from rows, so a company says which Items its shop sells. It is a Single,
**Shop Catalog Settings** (System Manager; Setup > Settings > Shop Catalog):

| Field | Does |
| --- | --- |
| Publish rows | The rows of the rule (below). An Item is listed when **any** row takes it. No rows: the rule is off, and nothing here runs |
| Only items with a price | For every row: an Item is listed only when it has an Item Price greater than zero in the Price List of Webshop Settings, with no Customer set, and valid today (Valid From empty or today or before, Valid Up To empty or today or after). Saving the settings is refused while Webshop Settings has no Price List |
| Website Warehouse | The warehouse whose stock the shop shows (a Link to Warehouse; a group warehouse is fine: the stock of the warehouses under it is added up, in one query for each part, see [Stock in a group warehouse](../group-stock.md)). The rule puts it on the Website Items it makes, and on a marked Website Item that has none. Empty: the rule sets no warehouse, as before |

Each row (the child table **Shop Catalog Row**) takes the Items that pass all of its tests. A test that is empty passes:

| Row field | Test |
| --- | --- |
| Row | A name for the people who read the list. The rule does not use it |
| Item groups | One Item Group on each line. The Item is in one of them or in a subgroup. Empty: any group, so the row then needs a filter |
| Only items matching (Set item filters) | The Item itself matches these filters |
| Only items in the BOM of items matching (Set BOM filters) | The Item is a line of the default, active, submitted BOM of an Item that matches these filters |

The two filters are the framework's own filters, the ones a list view and a Number Card use. **Set item filters** and
**Set BOM filters** open that picker on Item (`frappe.ui.FilterGroup`), and the picks are saved in the row as a JSON
list of `[doctype, fieldname, operator, value]`. They are not about brands or machines: a filter may use any Item
field, a custom field too, and a table of Item (such as Item Default). The framework makes every value a bound parameter. The
settings refuse a save when a filter reads a field Item does not have, or when Item cannot run it (an unknown
operator, say), and when a row has no Item Group and no filter (it would list every Item), names a group twice, or
names a group that does not exist. A BOM filter takes the BOM lines the same way the finished good filter does (see
"Finished good filter"): only a default, active, submitted BOM counts, and a BOM of another version, or one that is not
submitted, takes nothing.

Example for a company that sells the parts and the machines of two brands: a row **Parts** with Item groups `Spare
Parts` and the BOM filter *Brand in Acme, Birch*; and a row **Machines** with the Item groups of the machine types
(`Type A`, `Type B`, one on each line) and the item filter *Brand in Acme, Birch* and *Disabled = No*. A
different company could say "the Items whose Species is a mammal that swims in the ocean" in the same way, with a
custom field.

An Item is **in the rule** when it is enabled, any row takes it, and, with the price box ticked, it has that price.
Webshop's Website Item is the same record a person makes by hand, so the rule marks the
ones it makes with a Custom Field on Website Item, **Published by the catalog rule** (`published_by_catalog_rule`).
It changes only marked Website Items:

| The Item | Its Website Item | The rule |
| --- | --- | --- |
| in the rule | none | makes it with the mark, published (Webshop's `make_website_item`) |
| in the rule | marked, unpublished | publishes it |
| not in the rule | marked, published | unpublishes it |
| any | not marked: a person made it | nothing. It stays as the person left it, listed or hidden |

It **never deletes** a Website Item. A Website Item that a person made is never published or unpublished by the
rule, whether its Item is in the rule or not. A person takes a marked Website Item over by unticking its mark.
Turning the rule off (deleting every row) does nothing to the Website Items it made: they stay listed until a person
unpublishes them, or a row is added again.

- [The catalog rule's warehouse, and when it runs](when-it-runs.md): why the rule sets the Website Warehouse, and
  the save hooks and Publish now that bring Items to the rule
