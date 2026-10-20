// License: MIT
// The Parts Explorer's part picker: `hub_erp.parts`. A report page loads it when it needs it
// (`frappe.require("parts_picker.bundle.js")`), so no other page pays for it.
//
//   hub_erp.parts.attach(frappe.query_report, { tray: true, orders: ["Sales Order"] })
//       Makes the report's grid a picker. Returns { picks, grid, tray, render(datatable) }.
//   hub_erp.parts.add_to_table(frm, picks, { table_field, item_field, qty_field })
//       Puts picks ({ item_code, qty, ... }) into a form's item table, through ERPNext's own item trigger.
//   hub_erp.parts.make_order(doctype, picks)
//       Opens a new order with the picks in its items.

import { add_to_table, make_order } from "./parts_picker/add_to_table.js";
import { attach } from "./parts_picker/attach.js";
import { PartsGrid } from "./parts_picker/parts_grid.js";
import { first_qty, make_pick, Picks } from "./parts_picker/picks.js";
import { Tray } from "./parts_picker/tray.js";

frappe.provide("hub_erp.parts");
Object.assign(hub_erp.parts, { attach, add_to_table, make_order, Picks, PartsGrid, Tray, make_pick, first_qty });
