# Keys, defaults and clearing

The rest of [Getting data](getting-data.md#getting-data).

- **Key names.** The first part of a key is the DocType the answer is about (`"Item"`), so a change to that DocType clears it. An answer
  that is about no one DocType has a fixed name that starts with `hub:` (`"hub:external-apps"`, `"hub:scan"`): lowercase letters,
  digits, `_`, `.` and `-`. `keyOf` makes every key and throws for any other first part, so a page's name (`"item-explorer"`) is
  refused. Pick the DocType whose change makes the answer wrong; a form's script uses `frm.doctype`. A grid's keys are made with
  `keyOf` too (`item_explorer/query_keys.js`, `contractor_explorer/grid_keys.js`).
- **Defaults** (`data/store.js`). `staleTime` is 0: a read asks the server again each time, unless it names a longer `staleTime` (the
  Explorer grids trust a page for 5 minutes). An answer that no screen shows is dropped after 5 minutes (`gcTime`). There is no read
  again on the return to the browser tab (`refetchOnWindowFocus: false`): `act` and the framework's change messages clear what
  changed, and a read again on each return would ask the server for every grid page on screen. There is no retry: Desk's call
  already showed the refusal, and a retry would show it again.
- **Clearing.** After the commit of each save, insert and delete, the framework sends `list_update` to the DocType's room (as for its own
  list view). The first kept answer about a DocType joins that room (`frappe.realtime.doctype_subscribe`, `data/changes.js`). A
  `list_update` marks the DocType's kept answers old 1 second later (one clear for a burst of saves, such as a submit and its lines),
  and those on screen are read again. A message for a DocType with nothing kept clears nothing. The page never leaves a room,
  because the framework's list of the same DocType may still need it. The framework sends nothing for `frappe.db.set_value`, raw SQL, an
  import, a patch or a migrate, and nothing while the socket is down; a website page has no socket. For these, the short keep time is
  the backstop. A change that Hub Core makes outside `act` (a Desk form's save) can call `clear(doctype)`.
- **The lint rule.** `npm run lint` in `erp-app/hub_erp` (`template/hub/ci/data_calls.mjs`; CI and `scripts/pipeline-lint.sh` run it) fails on
  `new QueryClient` and on a direct call (`frappe.call`, `frappe.xcall`, `frappe.db.*`, `$.ajax`, `fetch(`) in Hub Core's
  front-end code (`hub_erp/` and `frontend/src/`). It does not read the module itself, tests (they may fake the module), the
  libraries in `public/js/lib/` or the built pages. A call with a real reason to stay direct has a comment with
  `data-call-ok: <reason>` on its line, or on a comment line just above it. Today two do: the file upload of Field Service (a form,
  not JSON), and the shop's wrap of the Webshop app's `frappe.call`.
