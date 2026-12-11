# The rules

| DocType | Number | Fields from their start | Words | Fewest characters |
| --- | --- | --- | --- | --- |
| Serial No | yes | – | – | 1 |
| Customer | yes | `customer_name` | yes | 2 |
| Issue | yes | `customer` | yes | 1 |
| Warranty Claim | yes | `customer`, `serial_no` | yes | 1 |
| RMA | yes | `customer` | yes | 1 |
| Sales Order | yes | `customer` | yes | 1 |
| Delivery Note | yes | `customer` | yes | 1 |
| Sales Invoice | yes | `customer` | yes | 1 |
| Task | yes | `serial_no`, `customer`, `warranty_claim` | yes | 1 |
| Warranty Coverage | yes | `serial_no` | – | 1 |
| Item | – | – | – | 3, through the ERP's Item Search Index (`index`, on `name` and `item_name`), or the Item table read for the page when the index cannot answer; templates and disabled Items by the start of their code |

A Task is also found by its customer's name: its `customer` points at a Customer that the Customer rule finds (`linked`, however
many customers that is). Field Service, the contractor portal's job lists and the contractor's money pages search
visits by this rule. The contractor's orders and invoices are found by the start of their number (`engine.number_filter`).

Each field named has an index: the ERP's, or one `search/indexes.py` makes. A Serial No is not found by its model or its
customer: those are shown under the number (its search fields), not searched. A Warranty Coverage is not found by its customer
or its coverage item for the same reason; its `serial_no` and `customer` have an index in the DocType itself.

A small table that does not grow with use (Supplier, Warehouse, Assignment Rule) needs no rule: the framework's search reads it in
a few milliseconds. A rule is added where a measurement shows a cost, or where the table grows with use.

## Searches outside the rules

A few searches read a small table, or match a value inside a list, and have no rule. Each escapes the text typed with
`shared/like.py`, so a `%` or `_` is matched as typed:

| Search | Where |
| --- | --- |
| The Contractor Explorer's Assignment Rule filter (the framework's search checks, `validate_and_sanitize_search_inputs`, too) | `service/contractors/api.py` `rule_query` |
| The Installation Note lines of a serial | `service/installation.py` `latest_note` |

## Add a DocType

1. Check that it needs one: a table that grows with use, or a search that a measurement shows is slow.
2. Pick the parts. A number or a code: `number`. A field to find by from its start: `fields_prefix`, and make sure it has an
   index. Names, emails and other words: `words`, and make sure the DocType is in Global Search (`global_search_doctypes`
   and the fields' "In Global Search").
3. For a stock or Hub Core DocType, add the rule to `HUB_CORE_RULES` in `search/rules.py`, and the index it needs to
   `search/indexes.py`. The router gives the DocType's Link boxes to the rule (see [One door](who-asks.md#one-door)).
4. For a company DocType, the company app adds the rule through its hook:

```python
# acme_custom/search.py
from hub_erp.search.rule import SearchRule


def rules():
	return [SearchRule("Bike", fields_prefix=("frame_number",), words=True)]


# acme_custom/hooks.py
hub_erp_search_rules = ["acme_custom.search.rules"]
```

A company rule for a DocType that Hub Core has a rule for replaces Hub Core's.
