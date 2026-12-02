# Guest checkout (`shop/guest/`)

A visitor adds to the cart and pays with an email, a name, a phone and an address, with no password. Webshop has no
guest checkout of its own (it sends a guest to the login page), and no free one exists for the framework, so this is it.

How it works, in the order the guest meets it:

1. **A guest adds to the cart.** `public/js/guest_checkout.js` calls `shopper.start`, the one guest-callable method
   that makes records. It makes a **shopper**: a Website User with a random address at `guest.invalid`, the Customer
   role, and the Customer and Contact that Webshop's own `get_party` makes, in the guest Customer Group. The browser
   is signed in as it, the page reloads and the item is added. From here the cart, the order page, the Pay button
   and the payment run as for any signed-in customer, so the two v16 payment fixes (`shop/payment.py`) and whichever
   Payment Gateway Account Webshop Settings names apply unchanged. No gateway is named in this app.
2. **Your details** (`details.py`). The cart page shows a card for the email, name, phone, optional company and the
   shipping (and billing) address, whose State / Province is a drop-down of the country's states that holds the code
   (see [State / Province](../../state-province.md)). It writes them on the shopper's own Customer (`hub_erp_guest_email`), its
   Contact, and two Addresses, and sets them on the cart. **Nothing the guest types puts the order on an existing
   Customer**, so a stranger who types a dealer's email gets the guest price list and cannot see or change anything
   of the dealer's. An order from such an email stays on a guest Customer. The email is looked up only at Place
   Order (step 3).
3. **Place Order** (`checkout.py`, an override of Webshop's `place_order`). Signed-in customers get Webshop's method
   unchanged. A shopper's order also gets the guest's email as its contact email (so the Payment Request and the
   gateway see a real payer), a User for that email (no password, no welcome mail, so the email link works later), and
   an email with the order and its link. No User is made when the email belongs to a Contact that is linked to a
   Customer that is not a guest Customer (one in the guest group, not disabled, with no price list and a guest email):
   the framework would write the guest's name over the Contact's, even when the Contact has a User under another email. With
   a Guest Customer Group set, Place Order also matches the email ([One guest Customer per
   email](one-customer-per-email.md)). The page then goes straight to the Pay step in the same session: paying never depends on opening an email.
4. **Later** (`order_link.py`). The order page and the email carry `/guest-order?order=...&exp=...&_signature=...`,
   signed with the framework's `get_signed_params` (HMAC-SHA512 with the site secret). It works for a **guest order**: a Sales
   Order whose Customer has `hub_erp_guest_email` set, whoever may sign in to that Customer. It expires after the
   number of days in Webshop Settings (60). The link signs no one in. A guest sees that one order, read-only (status, items,
   totals), and a Pay button while the order is unpaid and Webshop Settings has checkout on. The Pay button posts
   to `shop/payment.py` `pay_guest_order`, which checks the signature again and makes the Payment Request for that
   order only; after the payment the gateway comes back to the link. Someone signed in who may read the order goes
   to its order page. Someone signed in who may not stays signed in and is asked to sign out first, so a link from a
   stranger cannot swap their session. A bad, altered or expired link, or a signature for another order, says
   "invalid or has expired". The link is a bearer secret: anyone who holds it sees and can pay that one order, and
   nothing else of that guest or of any other customer.
5. **Sign in later** (`claim.py`). When someone signs in with the email link (the proof of the mailbox), the guest
   Customers that carry their email get them as a Portal User, so Webshop shows the guest orders in their account.
   This only links and never merges. The daily fold merges the guest Customers of one email into the oldest one
   (step 7).
6. **Clean-up** (`cleanup.py`, `daily`). A shopper older than 7 days with no order, no submitted Quotation, no Payment
   Request and a cart that has not changed is deleted with its cart, Addresses, Contact and Customer. The job reads
   past the shoppers it keeps, so shoppers that ordered never stop it; it deletes at most 200 a run.
7. **Fold** (`fold.py`, `daily_long`). Each newer guest Customer of an email is merged into the oldest one, a day
   after the last order of both. The shoppers of both are signed out and deleted. See [One guest Customer per
   email](one-customer-per-email.md).

- [Before the cart: no Customer "Guest"](visitor-party.md): a visitor's party is never saved, and how to remove an
  old Customer "Guest"
- [One guest Customer per email](one-customer-per-email.md): Place Order matches the email, and a daily job merges
  the guest Customers of one email

Settings, on Webshop Settings (a "Guest checkout" section made on install and migrate; the box is on until someone
unticks it): **Allow Guest Checkout**, **Guest Customer Group** (empty keeps Webshop's Default Customer Group, and turns off the email matching and the
fold) and
**Guest Order Link Valid (Days)**. With the box off, or with Webshop off, a guest gets Webshop's login page.

Abuse limits: see [Abuse limits of guest checkout](abuse-limits.md).

Known edges: an unpaid guest order is a Sales Order like any other unpaid Webshop order, and nothing here cancels it.
With no Guest Customer Group set, the guest Customers of one email are not folded; merge them in Desk if you want one.
