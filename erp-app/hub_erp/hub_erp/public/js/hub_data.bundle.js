// License: MIT
// The shared data module (data/) for the classic scripts of Desk and of the website: `hub_erp.data.call`, `read`, `act`,
// `askFirst`, `clear` and `keyOf` (docs/erp-app/frappe-ui-pages.md, "Getting data"). `app_include_js` and `web_include_js` load it first.
import { act, askFirst, call, CallError, clear, keyOf, read, serverReason, sharedClient } from "./data/index.js";

frappe.provide("hub_erp");
hub_erp.data = { act, askFirst, call, CallError, clear, keyOf, read, serverReason, client: sharedClient };
