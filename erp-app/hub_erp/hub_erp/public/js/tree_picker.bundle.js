// License: MIT
// The tree picker (tree_picker/, docs/erp-app/tree-picker.md) on every Desk page (`app_include_js`): it must wrap the framework's
// make_control before the first form is drawn. Vue is the framework's own copy, found by the bundle build (see package.json).
import { install } from "./tree_picker/control.js";
import { makePanel } from "./tree_picker/panel.js";

install(frappe, makePanel);
