# Supplier part numbers

An Item can have many suppliers: each is a row of the Item's Suppliers table (ERPNext's Item Supplier),
with ERPNext's own Supplier and Supplier Part Number. `apply_item_suppliers` runs on every install and
migrate of a site with ERPNext, and a second run saves nothing. It makes three Custom Fields:

- Item Supplier `supplier_part_name`: what the supplier calls the part (Odoo `product_name`).
- Item Supplier `min_order_qty`: the least that supplier sells in one order; 0 is no minimum (Odoo
  `supplierinfo.min_qty`). The ordering job raises a due part's quantity to it (see [Ordering](ordering.md#ordering)).
- Item `supplier_part_numbers`, read-only: every Supplier Part Number of the table, once each, in row
  order, joined with ", ". The Item `validate` hook (`doc_events`) rebuilds it on every save, so a
  removed row loses its number. It is empty when no row has a number. Each install and migrate
  also writes it on every Item whose stored value differs from its rows, such as an Item made before
  this field existed. It writes only that field, with no save and no new modified time.

It also adds `supplier_part_numbers` to the Item's search fields (a Property Setter on `search_fields`),
so ERPNext's Item search (`item_query`, the Item link field) finds an Item by any supplier's number.
It reads the list the site has now, ERPNext's `item_name,description,item_group,customer_code` or the
one a user set in Customize Form, and adds only the one name. It removes none. It adds the name only
once: the site default `hub_erp_supplier_part_numbers_search_field_added` records that it did. A user
who then removes the name in Customize Form keeps it removed. Suppliers and numbers are
data: add Item Supplier rows by hand or with Data Import of Item.
