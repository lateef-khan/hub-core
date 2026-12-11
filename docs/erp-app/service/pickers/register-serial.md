# Register a serial

**Register a serial** opens the Register dialog. It is also on the Customer form, with no case (see [Customer 360](../customer-360/summary.md)).

**Register a serial** (`public/js/register_serial.js`, `service/registration.py`). The customer's unit is made in one step: the Serial No
and a Warranty Coverage from the day it was bought. Customer, Serial No, Item (a registrable Item, see below) and Bought on are asked,
and Use when the Item's terms name two uses or more (`registration.uses_of`). Between Item and Use, the unit area holds what is known of the
serial as soon as it is typed, before a Use is picked (`show_unit` with `registration.unit_notes`: label and value lines and
yellow warnings, see [Warranty components](../warranty-coverage.md); it asks again when Bought on changes). Under the form, the coverage view says what the coverage will be (`registration.preview`: the Item's terms for that use
counted from that day, component by component, by the same rule as every screen, and the company's start-date hook when the serial
is typed); it waits for the Use when one is asked. A Serial No field a company added and marked
Mandatory, or "Allow in Quick Entry" in Customize Form, is in the dialog too (`registration.extra_fields`); `register_serial` takes
no value for any other field.

- When the typed serial exists, the dialog fills the Model by itself (`registration.item_of_serial`). A serial new to the ERP needs
  the Model picked. When the serial changes to a new one, a Model the dialog filled is cleared; a Model the person picked is kept.

- The Item list is `registration.registrable_items`. It finds the text anywhere in an Item's code or name through the Item
  rule's index (Item Search Index, see [Search](../../search/items.md#items)), from the third character; when the index cannot
  answer, it reads the Item table for the text. A disabled Item or a template, which the index leaves out, is found by the start of its code,
  and is then dropped, as it is not registrable. A new serial's Item is checked again on the server with the same rule
  (`rule.is_registrable`). An Item is registrable when it is enabled, is not a template (`has_variants`) and is not a warranty plan,
  and it either gives a warranty (a Warranty Terms row gives days or lifetime, or the Item's `warranty_period` gives days) or has Has Serial No on. A
  serial that exists keeps its own Item, whatever that Item is. There is no shop filter, flag or setting in the rule.
- Bought on cannot be a day to come; the server refuses it. A Bought on before the day the unit shipped (`Serial No.shipped_on`) only
  warns: the unit area says so, and the registration goes through, since a caller's dates are rough.
- For a serial that exists, the unit area says who sold it ("Sold through": the unit's `dealer`, or the dealer that owns it) and
  "Shipped on" (`registration.unit_notes`), as soon as the serial is typed, before the Use is picked. They are read-only: a person who cannot take the serial over sees neither.
- **Use.** An Item whose terms name two uses or more needs one of them; the server refuses none, and a use the terms do not name. An
  Item with one use takes it without asking. The coverage keeps the use (`Warranty Coverage.use`).
- A serial that does not exist is made with the customer as owner (`Serial No.customer`), so it is theirs also when the model gives no
  coverage; the Warranty Coverage it gets has the serial itself as its source.
- A serial that exists with no owner (it left the factory, or went to a dealer) is taken over by the customer. So is a serial a
  dealer owns (a Customer of the dealer group, such as the buyer on a Delivery Note): the dealer moves to the unit's `dealer`
  ("Sold Through") when that is empty, and stays there. A serial of another customer that is not a dealer, of another model, still in the company's stock (it has a warehouse), or that is registered to this customer already, is
  refused.
- The Serial No and the coverage are one transaction. The person needs the right to create a Serial No and a Warranty Coverage, which
  a company gives its service staff (see [Rights by screen](../rights-by-screen.md)).
- **Proof of purchase** is an optional Attach field. `register_serial` takes the file URL (`proof_of_purchase`) and points the File at the
  Warranty Coverage it made (`attached_to_doctype`, `attached_to_name`) with `document_type` "Proof of purchase" (see [Typed
  attachments](../../typed-attachments.md#typed-attachments); when staff deleted or renamed that kind the File is attached with no kind); when the model gives no coverage the
  File goes on the Serial No. The file must be the person's own private upload that is not attached to a document yet (a receipt holds a name and an address), and the person needs the right to write it; any other file is
  refused and nothing is saved. Hub Core does not ask for it: whether a receipt is required is a company's rule.
- Not in the dialog: where the unit was bought. It is not a field of Hub Core; a company adds it as a Serial No field and it comes into
  the dialog by the rule above.
