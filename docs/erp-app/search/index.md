# Search

Hub Core finds documents in one place, `hub_erp/search/`. A **search rule** says how one DocType is found. One engine reads
every rule, and every search box that has a rule asks that engine. To make a search faster, change its rule.

## Pages

- [How a search finds](how-it-finds.md): The parts of a rule in order, one query with sub-queries, and what a search does not do
- [Who asks the engine](who-asks.md): Each caller, the one door every Link box search goes through, and the search boxes on a screen
- [The rules](rules.md): Each DocType's rule, the searches outside the rules, and how to add a DocType
- [Items](items.md): An Item found anywhere in its code or name through the ERP's Item Search Index, and the Item table when it cannot answer
- [Through a linking record](linking-record.md): A document found by a record that ties it to another, and the indexes the rules read
- [Timings](timings.md): Each search before and with its rule, measured on a large site
- [List search](list-search.md): One search box on every list whose DocType Global Search Settings turn on, and the hooks that change it
