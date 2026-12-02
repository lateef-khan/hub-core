# One guest Customer per email (`shop/guest/checkout.py`, `shop/guest/fold.py`)

Each guest checkout makes its own Customer, so a guest who orders twice has two. This keeps one guest Customer per
email, as Shopify does, with the ERP's own merge and sign-in. It works only with a **Guest Customer Group** set on
Webshop Settings. With it empty, nothing is matched or folded. It adds no field and no setting.

**A guest Customer** (`guest_customer.py`) has a guest email (`hub_erp_guest_email`), is in the Guest Customer
Group, is not disabled and has no price list of its own. When staff move a Customer out of the group, disable it or
give it a price list, it is an **account**. Code never folds an account, and never folds anything into one.

## At Place Order

Webshop places the order on the shopper's own Customer, as before: prices, stock, the credit check and the payment do
not change. Then `checkout.py` matches the email:

- **No Contact has the email yet.** A Contact with the email is made, linked to the guest Customer. At a later
  sign-in with the email, the ERP's sign-in hook (`create_customer_or_supplier`) then makes no other Customer, and
  Webshop's `get_party` finds the guest Customer and makes the person its Portal User. The person's account is their
  guest Customer, at the guest prices.
- **An account has the email**, on a linked Contact or as the User of one of its Portal Users. A note "Same email as
  <account>" goes on the timeline of the order and of the guest Customer, for the staff (a Website User has no Desk
  read on either). The order stays on the guest Customer, at the guest prices.
- **The reply and the timing are the same** whether or not the email matched, so a stranger cannot learn which
  emails have orders or an account. A match that cannot be written goes to the Error Log; the order stands.

## The fold (`daily_long`)

`fold.py` merges each newer guest Customer of an email into the oldest one. Only guest Customers with an order take
part; one whose guest typed the details and left is the clean-up's. The merge is the framework's own (`rename_doc` with
`merge`, the job behind Desk's "Merge with existing"). It moves the orders, payments, ledger rows, Addresses, Contacts
and attachments to the oldest Customer and deletes the newer one. It changes no amount and no rate. For each fold:

1. It waits until neither Customer has an order from the last day, so the payment in the checkout session is never
   touched.
2. It signs out the shoppers of both Customers. A shopper still signed in would become a Portal User of the oldest
   Customer and read every order of the email.
3. It merges in a savepoint, then deletes the shopper Users and the oldest Customer's shopper Portal User rows. Their
   Contacts stay, as the contact person of their orders.
4. It commits. A fold that fails is undone, goes to the Error Log ("Guest Customer ... could not be folded into
   ..."), and is tried again the next run. Its order stays valid on its own Customer.

A run makes at most 200 folds. The signed order link still works after a fold: it needs a guest order, not a shopper
(see [Guest checkout](index.md), step 4).

**An account with the same email.** Code never merges it. A person who signs in to it with the email gets the guest
Customers as a Portal User (`claim.py`). Staff merge in Desk when they judge it right.

**A stranger who types someone's email** adds an order to that email's guest history. The mailbox owner sees it after
the email-link sign-in, as on Shopify. The stranger gets no access to that history: their shopper is signed out and
deleted before its Customer is folded, and never becomes a Portal User of the oldest Customer.

**A site that has old duplicates.** The fold folds them too, 200 a run, from its first run. Before the deploy, run the
read-only dry-run list (a `bench execute` script kept outside this repository). It prints each email's guest
Customers with their order counts, and the folds of the first run. A Customer that an earlier sign-in made for a
guest's email (the ERP's sign-in hook) is not a guest Customer, so the fold leaves it.
