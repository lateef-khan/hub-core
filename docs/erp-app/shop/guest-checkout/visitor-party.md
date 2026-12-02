# Before the cart: no Customer "Guest" (`shop/guest/visitor_party.py`)

A visitor who is not signed in is the framework's user "Guest".
Webshop's `get_party` asks for its party to price a part and to show the cart, and on the first visit made a shared
Customer "Guest" with a Contact "Guest-Guest". `visitor_party.install` (a `before_request` and `before_job` hook) wraps
`get_party` so "Guest" gets a Customer that is never saved and has no name; the prices and the empty cart a visitor sees
do not change, and a shopper and every signed-in user get Webshop's own party. A site that made the Customer "Guest"
before keeps it. To remove it, delete the Contact "Guest-Guest" and then the Customer "Guest" in Desk (or with
`bench --site <site> console`: `frappe.delete_doc("Contact", "Guest-Guest")`, `frappe.delete_doc("Customer", "Guest")`,
`frappe.db.commit()`). The ERP refuses to delete a Customer that a saved document names; disable that one instead.
