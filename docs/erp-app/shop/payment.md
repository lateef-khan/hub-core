# Paying on the framework version 16 (`shop/payment.py`)

Three of Webshop's steps fail for a customer on the framework version 16. All three are carried here as overrides. They are not
sent upstream: the captain decided the shop's payment code stays in Hub Core.

1. **The Pay button gives 403.** Webshop's order page links to the ERP's `make_payment_request`
   (`webshop/templates/pages/order.html:41`). Since the ERP commit `a5c83dd11e` (2026-02-16, "fix: better
   permissions on make payment request") the method needs the Create right on Payment Request and the Read
   right on the order (`erpnext/accounts/doctype/payment_request/payment_request.py:589-590`). A customer has
   neither: the Customer role has no Payment Request right, and customers see orders through the portal rule
   (`has_website_permission`), not through Desk rights. Desk read rights on Sales Order are not safe to give,
   since a customer could then read orders through the REST API.
   `hub_erp.shop.payment.make_payment_request` stands in for the ERP's method
   (`override_whitelisted_methods`). A user who passes the ERP's two checks gets the ERP's method with all
   their arguments. Anyone else gets a Payment Request only for a Sales Order or Sales Invoice that the portal
   rule lets them read, made with raised rights, with these arguments and no others: `dt`, `dn`,
   `submit_doc=1`, `order_type="Shopping Cart"`, and `recipient_id` from the order's contact email (not from the
   caller; without it the gateway gets "Administrator" as the payer). A Purchase Order, which a supplier can read
   through the same rule, is refused.
2. **A paid order stays unpaid.** The gateway page calls the Payment Request's `on_payment_authorized` in the
   customer's session (`payments/templates/pages/stripe_checkout.py:71-85`, `make_payment`). Webshop's override
   calls `set_as_paid()` (`webshop/webshop/doctype/override_doctype/payment_request.py:39`), which makes a
   Payment Entry, and that needs account rights a customer lacks. The gateway wraps the call in `except
   Exception: frappe.log_error(...)` (`payments/payment_gateways/doctype/stripe_settings/stripe_settings.py:251-256`),
   so the card is charged, the customer sees "payment success", and the request stays "Requested" with no
   Payment Entry (frappe/payments issue 204). `hub_erp.shop.payment.PaymentRequest` extends Webshop's class
   (`override_doctype_class`) and runs `set_as_paid` with raised rights.
3. **A payment made while not signed in stays unpaid.** Webshop's `on_payment_authorized` returns at once for a Guest
   session (`webshop/webshop/doctype/override_doctype/payment_request.py:18-19`), and the Payment Request of the ERP version 16
   has no `on_payment_authorized`. So a customer who opens a Payment Request's email and pays without signing in is
   charged, sees the gateway's "Payment Success" page, and the request stays "Requested". `PaymentRequest` marks such
   a payment paid itself, with raised rights, for any Payment Request against a Sales Order: a guest's shop order
   (then it goes back to the order's signed link) and an order staff asked payment for with Create > Payment Request
   (then the gateway's success page stays, and its Continue goes to the home page). Only a gateway's callback calls
   `on_payment_authorized` (PayPal's `confirm_payment`, Stripe's and Braintree's `finalize_request`, Razorpay's), after
   the gateway confirmed the payment, with the status "Completed" (or "Authorized"); it is not a whitelisted method,
   so a request cannot call it. A Phone request (M-Pesa) is left to Webshop: its callback is not signed.

All three raise rights the way Webshop's `place_order` does: `system_permissions()`
(`webshop/webshop/shopping_cart/cart.py:25-48`, used at `:125`).

The framework lets the app that comes last in the installed apps win a hook that two apps set, so Webshop's own
`Payment Request` class would win over this one on a site that got `hub_erp` first and Webshop later. Each
install and migrate puts `payments` and `webshop` just before `hub_erp` in that list when they are after it
(`shop/app_order.py`; Desk's "Update Hooks Resolution Order" button writes the same list). The other apps
keep their order.

A PayPal payment also fails with `'str' object has no attribute 'get'`, because PayPal's reply comes back as a
string. `shop/paypal_nvp.py` reads it as a dict again until frappe/payments ships its fix (issue #256, PR #259);
its docstring says why and how. Search for `TODO(paypal-nvp)` to find every piece to remove then.
