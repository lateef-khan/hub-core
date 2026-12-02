// License: MIT
// The shared data module (docs/erp-app/frappe-ui-pages.md, "Getting data"). A bundle and a framework UI kit page import it from here; a
// classic Desk or website script uses the same functions as `hub_erp.data` (hub_data.bundle.js).
export { askFirst } from "./ask_first.js";
export { CallError, call, serverMessages, serverReason } from "./call.js";
export { doctypeOf, keyOf } from "./keys.js";
export { act, clear, read, readOptions, sharedClient } from "./store.js";
