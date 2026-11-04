// License: MIT
// The BOM box of the Item Explorer page and of the item picker (item_explorer/bom_choice.js), on every Desk page
// (`app_include_js`): the page's script adds its boxes as it loads, before the grid's bundle is in.
import { bomField, showBomChoices } from "./item_explorer/bom_choice.js";

frappe.provide("hub_erp.item_explorer");
hub_erp.item_explorer.bomField = bomField;
hub_erp.item_explorer.showBomChoices = (field) => showBomChoices(field, frappe.utils.escape_html);
