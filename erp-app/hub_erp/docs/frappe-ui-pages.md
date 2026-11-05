# The frappe-ui pages (`frontend/`)

Apps that are built with frappe-ui (Desk pages, the website page Field Service, and parts of a Desk form) share one project, `frontend/`: its own npm package (Vue, frappe-ui, Tailwind 3, Vite;
`package-lock.json`), with one folder for each page in `src/pages/` and what they share in `src/shared/`. Field Service
(`src/pages/field_service/`, a website page, see [Service: Field Service](service/field-service.md#service-field-service)) is the first.
`src/pages/customer_360/` is not a page either: it is the summary at the top of the Customer form (see [Service: the Customer summary and search](service/customer-360.md#service-the-customer-summary-and-search)), mounted by `public/js/customer.js` with `mountPart`.
`src/pages/coverage_list/` is not a page: it is the list of a coverage's components, a part of the forms and the dialog that show a
coverage (see [Warranty components](service/warranty-coverage.md)), mounted by `public/js/service_coverage.js` with `mountPart`.

| Where | Is |
| --- | --- |
| `src/pages/<page>/main.js` | The page's entry: it puts `window.hub_erp.<page>.mount(host, options)` on the window, with `mountPage(App, host, options)` (Desk) or `mountApp(App, host, options, [router])` (a website page, as Field Service does) |
| `src/pages/<page>/` | The page's own components, helpers and tests (`*.test.js`) |
| `src/shared/mount.js` | `mountPage`: gives the element the classes `hub-ui` and `hub-page` (see "Padding" below), provides what Desk gives the app (`host.js`), points frappe-ui's overlays at the element, and returns `show(route)` and `destroy`. `mountPart` does the same for a part of a form or a dialog, with `hub-ui` only, and returns `destroy` |
| `src/shared/host.js`, `i18n.js` | What the app asks Desk for (`call`, `open`, `user`, `storage`, `go`, `now`), and Desk's `__` |
| `src/shared/style.css` | The few rules of Tailwind's reset that a frappe-ui component leans on, inside `.hub-ui` |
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
