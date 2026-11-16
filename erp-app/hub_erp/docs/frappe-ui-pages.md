# The frappe-ui pages (`frontend/`)

Apps that are built with frappe-ui (Desk pages, the website page Field Service, and parts of a Desk form) share one project, `frontend/`: its own npm package (Vue, frappe-ui, Tailwind 3, Vite;
`package-lock.json`), with one folder for each page in `src/pages/` and what they share in `src/shared/`. Field Service
(`src/pages/field_service/`, a website page, see [Service: Field Service](service/field-service.md#service-field-service)) is the first.
`src/pages/contractor_money/` is a second website page: the Purchase Orders and Purchase Invoices of everyone who is shown ERPNext's own portal rows for them (a Supplier user, contractor or not, and a desk user) (see [Service: a contractor's Purchase Orders and Purchase Invoices](service/contractor-money.md)). It uses a few of Field Service's helpers (`field_service/lib/`).
`src/pages/customer_360/` is not a page either: it is the summary at the top of the Customer form (see [Service: the Customer summary and search](service/customer-360.md#service-the-customer-summary-and-search)), mounted by `public/js/customer.js` with `mountPart`.
`src/pages/address_suggestions/` is not a page either: it is the list of address suggestions under every Address Line 1 box,
in the Desk and the shop (see [Maps: Address suggestions](maps.md#address-suggestions-geolocationautocomplete)), mounted by
`public/js/address_autocomplete.js` with `mountPart`.
`src/pages/coverage_list/` is not a page: it is the list of a coverage's components, a part of the forms and the dialog that show a
coverage (see [Warranty components](service/warranty-coverage.md)), mounted by `public/js/service_coverage.js` with `mountPart`.

| Where | Is |
| --- | --- |
| `src/pages/<page>/main.js` | The page's entry: it puts `window.hub_erp.<page>.mount(host, options)` on the window, with `mountPage(App, host, options)` (Desk) or `mountApp(App, host, options, [router])` (a website page, as Field Service does) |
| `src/pages/<page>/` | The page's own components, helpers and tests (`*.test.js`) |
| `src/shared/mount.js` | `mountPage`: gives the element the classes `hub-ui` and `hub-page` (see "Padding" below), provides what Desk gives the app (`host.js`), points frappe-ui's overlays at the element, and returns `show(route)` and `destroy`. `mountPart` does the same for a part of a form or a dialog, with `hub-ui` only, and returns `destroy` |
| `src/shared/host.js`, `i18n.js` | What the app asks Desk for (`call`, `open`, `user`, `storage`, `go`, `now`), and Desk's `__` |
| `src/shared/style.css` | The few rules of Tailwind's reset that a frappe-ui component leans on, and the undo of Bootstrap's label margin, inside `.hub-ui` |
| `src/shared/style.test.js` | Runs `style.css` through the build's PostCSS plugins and checks that no rule of it reaches an element outside `.hub-ui` |
| `src/shared/test-setup.js`, `test-support.js` | What jsdom lacks, and fakes of Desk's side for component tests |
| `tailwind.config.js`, `postcss.config.js`, `scope-to-page.js`, `build.mjs` | The one Tailwind, PostCSS and Vite setup. Nothing in them names a page |

- **The look.** frappe-ui's colors, type and radii are the Espresso tokens Desk shares. Desk has Bootstrap's styles, so Tailwind's
  reset is not used, every utility is written under `.hub-ui`, and frappe-ui's overlays (a Select's list, a Dialog) teleport inside
  the page's element (frappe-ui's portal target) and not to `body`. `container` and `prose`, class names Desk may use, are not generated.
  No shop theme, no custom colors.
- **Nothing leaks into Desk.** A page's stylesheet stays loaded in Desk after the page is left. `important: ".hub-ui"` scopes only
  the utilities; frappe-ui's preset also writes element rules (`select`, `input`, `textarea`, `:focus-visible`, the font) outside it.
  `scope-to-page.js` (a PostCSS plugin in `postcss.config.js`) puts each of them under `:where(.hub-ui)`, which adds no specificity, so
  a Desk Select keeps Frappe's own arrow. Do not patch a Desk control's look from a page: scope the rule.
- **Padding.** Every custom Desk page of this app puts the class `hub-page` (`public/css/hub_page.css`, loaded on every Desk page) on the element
  that holds its content, because a Desk page body has no side padding. Add it to a new page; do not pad the sides page by page.
  `mountPage` adds it to a frappe-ui page's element. The Exploded View viewer in a form is not a page and has no `hub-page`.
- **Add a page.** Make `src/pages/<page>/main.js` (copy `field_service/main.js`, or `customer_360/main.js` for a part of a form) and its components. Make the Desk page
  (`hub_erp/hub_erp/page/<page>/`), whose script loads `/assets/hub_erp/frontend/<page>/<page>.css` and `.js` with `frappe.require`
  (Frappe adds the version for the cache) and calls `hub_erp.<page>.mount(element, {call, open, user, ...})`, then
  `show(frappe.get_route().slice(1))` on each `on_page_show`. Its calls are whitelisted functions in Python. `build.mjs` finds the page
  by its folder, and the tests by their names.
- **Build.** `node build.mjs` (`npm run build` here) builds each page to `hub_erp/public/frontend/<page>/<page>.js` and `.css`, one classic
  script and one stylesheet; git ignores them. `node build.mjs <page>` builds one. Frappe's `bench build --app hub_erp` runs `yarn build`
  of an app that has a `build` script, after its own bundles, and the app's `package.json` has one: `npm --prefix frontend ci
  --include=dev && npm --prefix frontend run build`. Both image builds already run `bench build --app hub_erp` (the ops kit's
  Dockerfile and `erp-app/test-site/site.Dockerfile`), so they need nothing new, but the build needs network, `yarn` (frappe_docker's image has
  it) and Node 20.19 or newer. Without `node_modules` in the app, Frappe runs `yarn install --frozen-lockfile` first and fails: run the app's
  `npm ci` as the image does. CI runs the tests (`npm ci && npm test` in `frontend/`, Vitest, jsdom and Vue Test Utils) and the build.
- **`@framework/ui`.** Frappe v16's own `apps/frappe/ui` is not used so far: it is a Vite-host package that builds on frappe-ui and pulls in
  its own dependencies (leaflet, cropperjs, vue-flow, CodeMirror), and none of its components (Link, FormLayout, Grid, ActivityTimeline,
  Composer) was on the first page. A page that needs one adds it to this project, with the dependencies it asks for.

## The shared list (a list that loads more as the user scrolls)

One list is used by both builds: `hub_erp/public/js/virtual_list/VirtualList.vue`. It is under `public/js` and not in `frontend/` because
the Desk bundles (the Item Explorer and Contractor Explorer grids, the tree picker's list) and the frappe-ui pages (the Done tab of Field Service, the Purchase Orders and Purchase Invoices pages of a contractor user, the Machines and History cards of the Customer summary) all use it, and
Frappe's own Vue only reaches code under `public/js`. The frappe-ui build imports it through `src/shared/virtual_list.js`; `build.mjs`
and `vitest.config.js` make it use this package's Vue and `@tanstack/vue-virtual` (`resolve.dedupe`), which `package.json` lists for that.
The component uses nothing of Desk or frappe-ui.

It draws only the rows on screen (TanStack Virtual), emits `more` before the user reaches the end (`virtual_list/paging.js`: when the drawn
rows are within 20 of the last loaded row; after a failed call, only when the user scrolls again), keeps one extra row at the end while there
is a next page (the loading row), and shows the `empty` slot when there are no rows and no call is on its way. The caller keeps its markup, its
data and its server call.

To make a new list:

1. Hold the rows loaded so far in an array and the three states: `hasMore` (there is a next page), `busy` (a call is on its way) and `failed`
   (the last call for the next page failed). TanStack Query's `useInfiniteQuery` gives them as `hasNextPage`, `isFetching` and
   `isFetchNextPageError`; a plain list sets them itself.
2. Use `<VirtualList :items :item-key :row-height :has-more :busy :failed @more="loadNextPage">`. The default slot gets `rows`
   (`{key, index, start, size, item}`: `item` is the row's data, or `null` for the loading row, which you draw as you like) and `totalSize`.
   Draw a wrapper of `totalSize` pixels high and each row in it at `translateY(row.start)`.
3. `scroll="self"` (the default) when the list is a box of its own: give it a height and `overflow: auto`, as `.pe-scroll` does.
   `scroll="ancestor"` when the list is part of a page, such as a page in a frappe-ui shell: the nearest element above it that scrolls up and
   down scrolls. `scroll="window"` when the list is part of a web page that scrolls as a whole (the shop's product list): the browser window
   scrolls (TanStack's window virtualizer), and the list reads where it starts in the page. A list does not change its mode after it is made.
4. Rows of different heights: a guess in `row-height`, and `:ref="measure"` with `:data-index="row.index"` on each row's element
   (the slot gives `measure`); `gap` is the space between two rows.
5. Test it with a size given to the scroll box: jsdom lays nothing out (`frontend/src/desk/virtual_list.test.js` shows how; for `scroll="window"` it gives
   `window.innerHeight` and moves `window.scrollY`).

The list also tells the caller which row is at the top of the screen (`top`, for example to write the place in the page address) and takes a
`lookahead`, the number of rows before the last loaded row at which it asks for the next page (20 by default; a list of tall rows, like the shop's cards, asks for fewer).

`Field Service`'s Done tab (`JobList.vue`) and the Purchase Orders and Purchase Invoices pages (`PagedRows.vue`) are the example of a page list and the Item Explorer (`ItemExplorer.vue`) of a grid.
