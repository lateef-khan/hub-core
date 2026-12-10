# Getting data

Every Hub Core screen asks the server through one module, `hub_erp/public/js/data/`: the Desk form and list scripts, the Desk
pages, the Item Explorer and Contractor Explorer grids, the tree picker, the shop's scripts and the UI-kit pages. A page has one TanStack Query
store (`QueryClient`), shared by every tool on it, so two tools that read the same thing make one call and show one answer.

| Where | How it gets the module |
| --- | --- |
| A classic script (`doctype_js`, a list script, a Desk page's script, a shop script) | `hub_erp.data` (`hub_data.bundle.js`, which `app_include_js` and `web_include_js` load before every other Hub Core script) |
| A Desk bundle (`*.bundle.js`) or a UI-kit page | `import { read, act, call } from ".../public/js/data/index.js"`. Each bundle gets its own copy of the code, but the store is kept on the page (`globalThis`), so all copies share it |
| A Vue app (`VueQueryPlugin`) | `app.use(VueQueryPlugin, { queryClient: vueClient() })` (`data/vue.js`) |
| A UI-kit page | `host.call` (`src/shared/host.js`): the Desk script that mounts the page gives it a `call` of the module; a website page's `page_options.js` uses `data/call.js` |

- **Read.** `read(first, method, args, options)` runs a whitelisted method that changes nothing and keeps its answer under the key
  `[first, method, args]`. Two reads of one key at once make one call. A Vue component uses `useQuery(readOptions(...))`, or
  `useQuery` with its own `queryFn` that calls `call(method, args, { signal })`. `options` may hold `staleTime` (how long the answer
  is trusted without a new call), and what `call` takes.
- **Act.** `act(method, args, { clears })` runs a method that changes data. `clears` is required: the DocTypes the call may change
  (`[]` when it changes nothing kept). After the call succeeds, the kept answers of each of these DocTypes are marked old, and those on
  screen are read again. A refusal clears nothing.
- **Ask first.** `askFirst(action, method, args, options)` is `act` for an action a company app may ask questions of
  first (`hub_erp_ask_first`, see [Ask first](../company-hooks.md#ask-first)). It shows the action's questions in one box, then
  runs `act` with the answers as `args.answers`. With no questions it runs `act` at once. Closing the box runs nothing, and the
  promise ends with `undefined`. `options` is what `act` takes, plus `title`, the box's title.
- **Call.** `call(method, args, options)` is the one door both use. Use it only for a call whose answer is not kept and that changes
  nothing kept, such as a draft that is not saved yet (`make_*`). `options`: `signal` (an `AbortSignal`: the call stops and the promise
  rejects with the signal's reason), `silent` (no framework dialog: a refusal only rejects), `type: "GET"` (a method that allows only
  GET), and Desk's `btn`, `freeze` and `freeze_message`. A refusal rejects with a `CallError`: `answer` is the framework's answer, `exc_type`
  its exception, and `serverReason(error)` the server's sentence, for a screen that says it in place.
- **How the call goes.** On a Desk page, a call goes through Desk's `frappe.call`, so a refusal opens the framework's dialog, `freeze`
  and `btn` work, and an ended session goes to the login. On a website page, and for a `silent` call anywhere, it goes through `fetch`
  as JSON with the page's CSRF token. The website's `frappe.call` has no handler for HTTP 400, 401 or 500, so such a call would never
  end. Desk's opens a dialog for a refusal even when it is told to be silent. A website call that is not `silent` shows the server's
  messages in the framework's "Message" dialog.
Key names, defaults, clearing and the lint rule are in [Keys, defaults and clearing](data-keys.md).
