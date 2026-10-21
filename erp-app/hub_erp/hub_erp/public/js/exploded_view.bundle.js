// License: MIT
// The Exploded View viewer as a bundle (`frappe.require("exploded_view.bundle.js")`): `hub_erp.exploded_view.mount`. The page
// and the forms that open it are in page/exploded_view_viewer/ and public/js/{item,bom}.js. The style is
// exploded_view.bundle.css, which the caller requires with it.
import { mountViewer } from "./exploded_view/viewer.js";

frappe.provide("hub_erp.exploded_view");
hub_erp.exploded_view.mount = mountViewer;
