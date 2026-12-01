# Warranty Claim Part

The child table of a Warranty Claim, Odoo's repair line (module Hub ERP). Its place on the claim is in [Service: intake and order](intake-and-order.md#service-intake-and-order).

| Field | Is |
| --- | --- |
| `action` | `Add` (a part for the customer) or `Remove` (the faulty part that comes out). The two do different things in [Parts and billing](parts-and-billing.md), so this one is a fixed list |
| `item_code`, `item_name`, `qty`, `serial_no` | The part. A quantity must be more than 0 |
| `warehouse` | Where an Added part is taken from, or a Removed part is put |
| `covered` | Given under warranty, so sold at rate 0 and charged to the Company's `warranty_expense_account`. Set per row; a row whose Item is set starts Covered as the unit's coverage covers that Item (its own component, else Parts). Only the coverage or the override lets it be ticked (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)) |
| `override_covered` ("Override Covered") | Read-only, set only by the server. The row was Covered when an approver saved the claim with the Coverage Override (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)) |
| `task` | The visit (a Task) that used or removed the part. It must be a Task of this claim (see [Service: the visit](visit.md#service-the-visit)) |
| `installed` | A contractor ticked the part as put in on its visit, in [Field Service](field-service.md#a-contractors-field-service). It changes nothing else: coverage and billing do not read it |
| `sales_order_item`, `stock_entry` | Read-only. Filled when the part is on a Sales Order, or received into stock (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)) |
| `delivery_doctype`, `delivery_name` ("Shipped On") | Read-only. The Delivery Note, or Sales Invoice that updates stock, that shipped the last of an `Add` part (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)) |
| `sent_out_doctype`, `sent_out_name` ("Sent Out On") | Read-only. The Stock Entry that scraps a `Remove` part, or the Purchase Receipt return that sends it back to the supplier (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)) |
