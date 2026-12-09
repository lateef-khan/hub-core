# Address suggestions (`geolocation/autocomplete/`)

Every box named `address_line1` or `address_line_1` gets a list of suggestions while a person types, in the Desk and in
the shop, with "Enable Address Autocompletion" on:

- **The Desk:** an Address form, its quick entry, a Warehouse's or any other form's address fields, and every dialog.
  The framework draws all of them with its Data control, so `public/js/address_autocomplete.js` (in `app_include_js`) adds the
  list to that control once, and a new screen gets it with no code. A list's filter box is left alone.
- **The shop's /cart:** Webshop's New Address pop-up for a signed-in customer is a framework dialog, so the same script (in
  `web_include_js`) covers it. The guest's "Your details" card is plain boxes: `guest_checkout.js` hands its two Address Line
  1 boxes (shipping and billing) to `hub_erp.address_autocomplete.attach`.

The list is one UI-kit part, `frontend/src/pages/address_suggestions/` (see [The UI-kit pages](../frappe-ui-pages/index.md)),
the same in the Desk and the shop. The script loads it the first time a person types in such a box, with the build version
the server names, so a page that never uses it loads nothing.

- It asks after 3 letters and a pause of 300 ms in the typing, and drops an answer to older text.
- A row shows the street in bold and the city, state and zip under it; up to 5 rows. On a phone the rows are taller.
- The arrow keys move, Enter picks, Escape closes the list and keeps what was typed (not the dialog around it), and leaving
  the box closes it. A value the browser's autofill puts in the box opens no list, so autofill keeps working.
- The foot of the open list is a thin grey credit line: the service that answered ("Powered by Geoapify", "Search by
  LocationIQ.com") unless its row has Show Service Credit off, and "© OpenStreetMap contributors" for OpenStreetMap data.
- No match: one grey row, "No address found. Type the address yourself."
- When no service answers, or the call fails, the list does not open: the box is a plain text box, and nothing blocks a
  save or an order.

A pick fills the fields of the same screen from one name list (in `address_autocomplete.js`): Address Line 1, City,
County, Country, State (the country is set first, as the State box lists the states of its country), the postal code (`pincode`, `zip`, `zip_code`, `pin` or `postal_code`). A field the screen does
not have is skipped, and Address Line 2 is never changed. When the picked place is a whole street with no house number
(OpenStreetMap often knows the street but not the building) and the typed text starts with a number, that number is kept
in front: "411 Woody Hayes Dr" and a pick of "Woody Hayes Dr" give "411 Woody Hayes Dr". The map point is made after the
save, as above.

The two calls, `geolocation/autocomplete/api.py` `suggest(text)` and `pick(id, text)`, need a signed-in user (a shop guest is a
throwaway shopper by the time the cart shows its boxes). Each person has 150 calls in 10 minutes and each network address
600, so a bot cannot spend the services' free quota; text longer than 200 letters asks nothing. A suggestion's place is
kept in the cache for an hour, so a pick makes no second call; when it is gone, a service that can look a place up by
its id (LocationIQ) is asked. The key of a service never leaves the server.

The framework's "New Address" search (the dialog a Customer's or Supplier's New Address opens with autocompletion on) asks the
same services: its one server call is overridden (`override_whitelisted_methods`, `autocomplete/frappe_search.py`). It
counts against the same 600 calls of the network address.
