# Near and distance in the Contractor Explorer

The Contractor Explorer measures how far each contractor's office is from one place, the **origin**:

- **Near** typed in the filters (an address or a postal code), geocoded with `geocode_text`. A text the provider does not
  place gives no distances, and the line above the grid says so.
- Else the visit Book visit picks for, when the user may read it: its Service Address, or the Customer's primary Address.

A contractor's office is its Supplier's primary Address (`supplier_primary_address`). The **Distance** column is the
straight line between the two points (the haversine formula, `service/contractors/utils/distance.py`), in the Distance
Unit of Geolocation Settings, to one decimal. A contractor with no office point has no distance. Distance does not rank the
contractors and does not filter them out: the area a contractor serves stays its postal code prefixes and territories.

With an origin, on the Desk page and in the Book visit dialog alike, the rows start sorted by distance, the nearest first,
and a contractor with no office point last (`startSorting` in `public/js/contractor_explorer/grid_keys.js`). The line above
the grid says which order is in use. A click on another heading sorts by that column, and **Rank by the rule** on that line
goes back to the assignment rule's order in one click. A new origin (another Near typed) starts with the nearest first
again. With no origin, a Near the provider does not place, or a Distance column the office has hidden on the Desk page,
the rows keep the rule's order.

A map shows the origin (an orange pin) and the office of each contractor loaded so far, with its distance, and a Heat box.
With an origin, the map centres on it and zooms to show it with the nearest 10 offices that have a point, fewer when fewer
are loaded (`public/js/map/near_view.js`). It zooms again only for a new origin: more rows coming in as the user scrolls,
or another sort, do not move it. With no origin, it fits every pin.
Where the map goes depends on the room the grid has, on the Desk page and in the Book visit dialog alike. From 1000 px wide
it sits to the right of the list, as tall as the list, and the mouse on a row lights its pin as the mouse on a pin lights
its row. Narrower, it sits above the list. The grid watches its own width, so the map moves when the window or the dialog is
resized. On the Desk page a **Hide map** button above the list gives the list the whole width, and **Show map** brings the
map back; the choice stays in the browser. The Book visit dialog has no buttons: its map is always shown.
A click on an office scrolls to its row and marks it; in the Book visit dialog it also picks that contractor.
