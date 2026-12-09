# Service: dealers

A **dealer** is a Customer that buys units from the company to sell on, kept the way the ERP keeps any buyer: a **Customer** in the
**dealer group** of Support Settings (section "Dealers", `dealer_group`), or in a group under it. The group also carries what the ERP
keeps on a Customer Group, such as a default price list. The ERP's Sales Partner is a commission record and is not used. A dealer that
also repairs is a Supplier of the contractor group, tied to its Customer with the ERP's Party Link.

**The starting setup** (`service/dealers/seeds.py`): the Customer Group **Dealers** (a group, so a company can add child groups such as
one for each sales channel), under the ERP's root Customer Group, named in `dealer_group`. Site setup makes it right after the wizard (`service.apply.seed_service`); a migrate runs it again, with no change when it is there. It is made once, the first time the setting
has never been saved. A setting the company cleared stays clear, and with none, no Customer is a dealer.

**On the unit** (Serial No custom fields, made by `service.apply.apply_service_fields`):

| Field | Is |
| --- | --- |
| `dealer` (Link Customer, "Sold Through") | The dealer the unit was sold through. It stays when the end customer registers the unit |
| `shipped_on` (Date) | The day the unit left the company. A company that loads shipments from another system fills it too |

**A sale to a dealer** (`service/sales.py`): a Delivery Note, or a Sales Invoice that updates stock, to a dealer makes **no standard
coverage**, since the warranty starts when the end customer buys. It writes the dealer on each unit's `dealer`, and the posting date on
`shipped_on`, each only where the unit has none, whatever the setting `warranty_starts_on` is. A Sales Invoice that moves no stock,
when the setting is Invoice date, writes the dealer alone. Cancelling such a delivery, or a return of it (a Delivery Note return, or
a Sales Invoice return that updates stock), clears `dealer` and `shipped_on` on each unit that still names that dealer; a return
also voids whatever coverage the unit has. Cancelling the return writes the dealer back, with the posting date of the delivery it
returned as `shipped_on`, each only where the unit has none.

**The end customer registers the unit** (the Register a serial dialog): a unit owned by a dealer is taken over by the customer, the
dealer moves to `dealer` when that is empty, and the coverage starts on the day the customer says (see [Service: the pickers of the
case](pickers/index.md#service-the-pickers-of-the-case)). The dialog's unit area says "Sold through" and "Shipped on" as soon as the serial is typed, and warns, without refusing, when Bought on is before Shipped on.

**Preferred contractors** are the Customer's section "Preferred Contractors", on every Customer, a dealer or not. A visit uses its
own customer's first when one of that customer's rows holds for the visit's postal code or territory; else it falls back to the
unit's `dealer` (see [Service: contractors](contractors/setup.md#setup-fields-starting-setup-labor-pricing-and-skills)).
