# The framework's Map view through the Address (`maps/map_view.py`)

The framework's Map view (the Map entry of a list's view menu) draws a DocType that has a `location` field, or `latitude`
and `longitude` fields. A visit (Task) has neither: its place is its Service Address. **Map Settings** (Setup ›
Settings) lists each DocType whose place is a Link to an Address:

| Column | Does |
| --- | --- |
| DocType | The list that gets the Map view |
| Address Field | The field of that DocType that links to the Address |
| Label Field | What a pin shows. Empty: the record's ID |

The service seeds the row **Task**, Address Field `service_address`, Label Field `subject`, when Map Settings has no Task
row.

A save of Map Settings makes one List Client Script for each row, "Hub Core Map: <DocType>", and deletes the one of a
row taken out. The framework runs a Client Script after the DocType's list scripts, so it can turn the Map entry on and
draw the pins without a patch of the framework. The script calls `hub_erp.maps.address_map_view` (`public/js/address_map_view.bundle.js`,
in `app_include_js`), which reads the points of the records on the page from `get_points` and draws them with the Map
view's own code. `get_points` reads the records through the framework's `get_list`, so a user sees only the records they may
read; a record whose Address has no point has no pin. A user who may not read Addresses gets no pins.
