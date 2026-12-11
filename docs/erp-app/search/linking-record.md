# Through a linking record

A document can be found by a record that ties it to another document: an Assignment Offer holds a Purchase Order in
`purchase_order` and a Task in `reference_name`. `SearchRule.through` is a tuple of `Through` (`search/rule.py`): the linking
`record` DocType, its `field` that holds this document's name, its `linked_field` that holds the name of a `linked` document,
and the `(field, value)` pairs the record must hold (`where`). The document is found when such a record holds its name and the
name of a document that the linked DocType's rule finds, in one query:

```sql
purchase_order.name IN (SELECT purchase_order FROM `tabAssignment Offer`
    WHERE status = 'Accepted' AND ... AND reference_name IN (<the Task rule's names>))
```

The linked documents are read with the caller's rights, as for `linked`; the linking record is read past rights, as it only
ties the two documents, and the documents keep theirs. The record's `field` and `linked_field` need an index.

Hub Core uses it for a desk user's money search (`service/contractors/money.py` `ORDERS_BY_JOB`, [contractor money](../service/contractor-money.md)):
a Purchase Order through the Task its accepted Assignment Offer points at. That rule is not in `HUB_CORE_RULES`: a rule there would
also serve every Purchase Order Link box, which has its own search. A caller that reads with its order and page takes
`engine.condition_of(doctype, text, rule)` and puts it in its read's filters.

## Indexes

`search/indexes.py` makes the indexes the rules and Hub Core's lookups read, on every install and migrate. It makes what is
missing and leaves the rest.

| Index | How | Read by |
| --- | --- | --- |
| Serial No `customer` | Property Setter (`search_index`) | a customer's units |
| Contact Phone `phone` | Property Setter (`search_index`) | a whole phone number in the Customer list's search box |
| Task `serial_no`, Task `customer` | Property Setter (`search_index`) | the Task rule |
| The ERP's Item Search Index | Global Defaults > "Enable Item Search Index", turned on once a site; a later choice is kept | the Item rule, and the ERP's Item boxes |

Each is a Property Setter, as Customize Form's "Index" makes one, for a field of another app and for a Custom Field Hub Core
adds alike, so the framework keeps the index when it syncs the table. A site whose Customize Form has one for it, on or off,
keeps its choice.
