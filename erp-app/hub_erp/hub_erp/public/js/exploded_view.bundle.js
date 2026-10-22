// License: MIT
// The Exploded View viewer and its hotspot editor as a bundle (`frappe.require("exploded_view.bundle.js")`): `hub_erp.exploded_view.mount`. The page
// and the forms that open it are in page/exploded_view_viewer/ and public/js/{item,bom}.js. The style is
// exploded_view.bundle.css, which the caller requires with it.
import { createEditor } from "./exploded_view/editor.js";
import { planRows, spotsFromRows, viewRows } from "./exploded_view/rows.js";
import { mountViewer } from "./exploded_view/viewer.js";

frappe.provide("hub_erp.exploded_view");
hub_erp.exploded_view.mount = mountViewer;
// The hotspot editor of the Exploded View form: `createEditor(...)` is given to `mount` as `edit`, and `rows` joins its
// callouts to the form's hotspot rows.
hub_erp.exploded_view.createEditor = createEditor;
hub_erp.exploded_view.rows = { spotsFromRows, viewRows, planRows };
