# Service: the case path

A case is a chain of records: the Issue, the Warranty Claim made from it, the Sales Order that bills the claim's items, the shipment
that sends them and the visits of the claim. Every record names the one before it (`issue`, `warranty_claim`), so a form can find the whole
chain. The forms stay the home of the work. This section is the bar that shows where a record stands in its case, and the button of the
step that is next on each form.

- [The bar](bar.md): The bar, the one call and rule behind it, and several claims under one Issue.
- [Next steps](next-steps.md): The next-step buttons, Solved remotely, Resolution Type, and the tests.
